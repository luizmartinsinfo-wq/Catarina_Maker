from pathlib import Path
import sys
p=Path(sys.argv[1])
def edit(file,old,new):
    f=p/file;s=f.read_text(encoding='utf-8')
    if s.count(old)!=1: raise RuntimeError(f'{file}: expected one anchor ({s.count(old)}): {old[:120]}')
    f.write_text(s.replace(old,new,1),encoding='utf-8')
def section(file,start,end,new):
    f=p/file;s=f.read_text(encoding='utf-8');a=s.index(start);b=s.index(end,a);f.write_text(s[:a]+new+s[b:],encoding='utf-8')
main='src/main.cpp'
# Distinct physical audio identity in both operational reader and acknowledgement.
edit(main,'    int readOfficialDay(QDate day',r'''    static QString pathKey(QString path){
        path.replace('\\','/');return QDir::cleanPath(path).toCaseFolded();
    }
    QHash<QString,const Track*> pathIndex() const {
        QHash<QString,const Track*> out;
        for(const auto& t:catalog)if(isAudio(&t)){
            auto key=pathKey(q(t.path));
            if(out.contains(key))out[key]=nullptr;else out.insert(key,&t);
        }
        return out;
    }
    QString operationalToken(const catarina::Item& item,const QHash<QString,const Track*>& paths) const {
        if(item.type==catarina::ItemType::Pause)return "PAUSA";
        if(item.type==catarina::ItemType::Txt)return "[TXT:"+q(item.path)+"]";
        if(item.type!=catarina::ItemType::Tts&&!item.path.empty()){
            auto t=paths.value(pathKey(mappedAudioPath(q(item.path))),nullptr);
            if(t)return q(t->token);
            // Never replace an unknown recorded path with another member of its code pool.
            return "[CAMINHO:"+q(item.path)+"]";
        }
        if(!item.code.empty())return q(item.code);
        return "["+q(item.title)+"]";
    }
    int readOfficialDay(QDate day''')
edit(main,'for(const auto* block:projection.blocks){const auto& b=*block;times.insert(b.minuteOfDay);','const auto paths=pathIndex();\n        for(const auto* block:projection.blocks){const auto& b=*block;times.insert(b.minuteOfDay);')
section(main,'                QString code=q(item.code);','                Slot slot{b.minuteOfDay',r'''                QString code=operationalToken(item,paths);
                if(code=="PAUSA")code="@PAUSA";
''')
edit(main,'for(auto block:projection.blocks){auto& row=b[block->minuteOfDay];','const auto paths=pathIndex();\n        for(auto block:projection.blocks){auto& row=b[block->minuteOfDay];')
section(main,'            for(auto& item:block->items){QString code=q(item.code);','        }return true;',r'''            for(auto& item:block->items)row.push_back(u(publicationCode(operationalToken(item,paths))));
''')
# Current/started blocks are protected even if a stale seal list is incomplete.
edit(main,'protectedMinutes=publicationProtection(live.timeline.blocks(),u(loadedDate.toString("yyyy-MM-dd")),sealed,manual);',r'''if(auto id=live.timeline.currentBlockId())sealed.insert(*id);
        // The dated TXT is the master for unstarted blocks, including prior manual edits.
        protectedMinutes=publicationProtection(live.timeline.blocks(),u(loadedDate.toString("yyyy-MM-dd")),sealed,{});
        if(loadedDate==QDate::currentDate())for(int m=0;m<=automaticCutoff(loadedDate);++m)protectedMinutes.insert(m);''')
# TXT names and codes use indexed matching, exact first, normalized unique second.
# A folder/shared code is an intentional selection, not an absent file.
edit(main,'    void gradeSlots(const GradeRead& read',r'''    static QString nameKey(QString v){
        v=v.normalized(QString::NormalizationForm_D).toCaseFolded();
        QString out;for(QChar ch:v)if(ch.category()!=QChar::Mark_NonSpacing&&ch.category()!=QChar::Mark_SpacingCombining&&ch.category()!=QChar::Mark_Enclosing)out+=ch;
        return out;
    }
    void gradeSlots(const GradeRead& read''')
edit(main,'QSet<QString> cats;QHash<QString,int> counts;QHash<QString,const Track*> direct;\n        for(const auto& t:catalog){cats.insert(q(t.category));direct.insert(q(t.token).toUpper(),&t);if(!t.originalCode.empty())++counts[q(t.originalCode).toUpper()];}',r'''QSet<QString> cats;QHash<QString,int> counts;QHash<QString,const Track*> direct,exactNames,foldedNames;
        auto add=[](auto& index,const QString& key,const Track* track){
            if(index.contains(key)&&index.value(key)!=track)index[key]=nullptr;else if(!index.contains(key))index.insert(key,track);
        };
        for(const auto& t:catalog){
            cats.insert(q(t.category));add(direct,q(t.token).toUpper(),&t);
            if(!t.originalCode.empty())++counts[q(t.originalCode).toUpper()];
            if(isAudio(&t)){auto f=QFileInfo(q(t.path));for(auto name:{f.fileName(),f.completeBaseName()}){add(exactNames,name,&t);add(foldedNames,nameKey(name),&t);}}
        }''')
section(main,'                const bool repeated=counts.value(code)>1;','                next.push_back(std::move(v));',r'''                const bool repeated=counts.value(code)>1;
                auto t=direct.value(code,nullptr);
                const bool cat=!t&&cats.contains(code);
                if(!t&&(cat||repeated)){
                    const auto src=cat?code:"@RODIZIO:"+code;
                    next.push_back({b.minuteOfDay,u(src),{},true,false});
                    continue;
                }
                if(!t&&!raw.startsWith("[TXT:",Qt::CaseInsensitive)){
                    QString wanted=raw;
                    if(wanted.startsWith('[')&&wanted.endsWith(']'))wanted=wanted.mid(1,wanted.size()-2).replace("\\]","]");
                    t=exactNames.contains(wanted)?exactNames.value(wanted):foldedNames.value(nameKey(wanted));
                }
                auto stored=t?t->token:u(raw);
                Slot v{b.minuteOfDay,stored,stored,false,true};
''')
# Existing draft: repair actual recorded path without choosing another recording.
edit(main,'void repairSlots(std::vector<Slot>& entries){for(auto& v:entries){if(v.category||!v.officialTitle.empty()||v.token.empty()||lookup(catalog,v.token))continue;if(auto t=resolveTrack(q(v.token))){v.source=t->token;v.token=t->token;}}}',r'''void repairSlots(std::vector<Slot>& entries){
        const auto paths=pathIndex();
        for(auto& v:entries){
            if(v.category||v.token.empty())continue;
            if(!v.officialPath.empty()){
                if(auto t=paths.value(pathKey(mappedAudioPath(q(v.officialPath))),nullptr)){v.source=t->token;v.token=t->token;}
                continue;
            }
            if(!v.officialTitle.empty()||lookup(catalog,v.token))continue;
            if(auto t=resolveTrack(q(v.token))){v.source=t->token;v.token=t->token;}
        }
    }''')
# Unselected pools in a dated TXT are valid instructions, not missing audio files.
edit(main,'auto t=q(slots_[i].token);return t=="PAUSA"',r'''const auto& s=slots_[i];auto t=q(s.token);
        if(s.category&&s.token.empty()&&std::any_of(catalog.begin(),catalog.end(),[&](const Track& tr){return matchesSource(tr,s.source);}))return true;
        return t=="PAUSA"''')
# Keep the pool source in comparisons. No internal identifier is ever written to TXT.
edit(main,'u(publicationCode(q(s.token)))','u(publicationCode(q(s.token.empty()?s.source:s.token)))')
edit(main,'if(code=="@PAUSA")return "PAUSA";','if(code.startsWith("@RODIZIO:"))return code.mid(9);if(code=="@PAUSA")return "PAUSA";')
# Validate physical identity against a fresh catalog before serializing edited items.
edit(main,'    void publishGrade(bool manual){',r'''    QString verifiedTxtToken(const std::string& code,const catarina::catalog::Catalog& fresh,const QHash<QString,const Track*>& index,const QHash<QString,int>& names,const QHash<QString,int>& stems) const {
        auto c=q(code);if(c=="PAUSA"||c=="HORA_CERTA")return c;
        auto t=index.value(c,nullptr);
        if(c.startsWith("TTS_")&&t&&t->category=="TTS"&&localTxtToken(code)){
            std::vector<Track> currentTts;QSet<QString> codes;QStringList cats;importTts(currentTts,codes,cats);if(codes.contains(c))return c;return {};
        }
        if(c.startsWith("[TXT:")&&c.endsWith("]")&&localTxtToken(code)){
            QFileInfo f(mappedAudioPath(c.mid(5,c.size()-6)));if(f.isFile()&&f.isReadable())return c;return {};
        }
        if(!t||!isAudio(t)||!QFileInfo(q(t->path)).isFile()||!QFileInfo(q(t->path)).isReadable())return {};
        auto original=t->originalCode.empty()?t->token:t->originalCode;auto records=fresh.byCode(original);
        for(auto rec:records){
            if(rec->category=="COMERCIAL"||pathKey(mappedAudioPath(q(rec->path)))!=pathKey(q(t->path)))continue;
            if(records.size()==1&&localTxtToken(original))return q(original);
            QFileInfo f(q(rec->filename));auto name=f.fileName();
            if(names.value(nameKey(name))!=1||stems.value(nameKey(f.completeBaseName()))!=1)return {};
            name.replace("]","\\]");auto result="["+name+"]";return localTxtToken(u(result))?result:QString();
        }
        return {};
    }
    bool dailyEdit() const {
        return alternateSource&&loadedDate.isValid()&&datedGradeStem(u(QFileInfo(originFile).completeBaseName()),u(loadedDate.toString("dd-MM-yyyy")));
    }
    CodeBlocks txtLiveBase;
    PublishPlan makePublishPlan(const CodeBlocks& live,const std::set<int>& prot,bool today,bool exists,int cutoff) const {
        if(!dailyEdit())return publicationPlan(publishBase,slotCodes(),!today&&!exists?publishBase:liveForPublication(live,publishPending,publishPrior),prot,today,cutoff);
        auto draft=slotCodes();
        auto out=publicationPlan(publishBase,draft,publishBase,prot,false,cutoff);
        auto current=liveForPublication(live,publishPending,publishPrior);
        for(auto& [m,desired]:out.changes){
            auto a=current.find(m);auto b=txtLiveBase.find(m);
            if((a==current.end())!=(b==txtLiveBase.end())||
               (a!=current.end()&&a->second!=b->second&&a->second!=desired)){
                out.error="Conflito com a programacao operacional no minuto "+std::to_string(m);return out;
            }
        }
        return out;
    }
    void publishGrade(bool manual){''')
# importTts is a non-const member in original. Do not add a const requirement.
edit(main,'const QHash<QString,int>& stems) const {','const QHash<QString,int>& stems) {')
edit(main,'if(alternateSource){\n            if(!manual)', 'if(alternateSource&&!dailyEdit()){\n            if(!manual)')
edit(main,'if(!realCatalog||alternateSource)return;','if(!realCatalog||(alternateSource&&!dailyEdit()))return;')
edit(main,'publishReady=false;legacyDraft=false;autoDate=false;publishSentAt=0;publishBase.clear();','publishReady=false;legacyDraft=false;autoDate=false;publishSentAt=0;txtLiveBase.clear();publishBase.clear();')
edit(main,'QJsonObject obj{{"date",loadedDate.toString(Qt::ISODate)},','QJsonObject obj{{"identityVersion",105},{"txtLiveBase",blocksJson(txtLiveBase)},{"date",loadedDate.toString(Qt::ISODate)},')
edit(main,'if(obj.value("date").toString()==loadedDate.toString(Qt::ISODate)&&','if(obj.value("identityVersion").toInt()==105&&obj.value("date").toString()==loadedDate.toString(Qt::ISODate)&&')
edit(main,'publishBase=jsonBlocks(obj.value("base").toObject());','txtLiveBase=jsonBlocks(obj.value("txtLiveBase").toObject());publishBase=jsonBlocks(obj.value("base").toObject());')
edit(main,'if(loadedDate==QDate::currentDate()&&!exists)return;if(official&&slotCodes()!=publishBase)return;publishReady=true;autoDate=official;', 'if(loadedDate==QDate::currentDate()&&!exists)return;if(official&&slotCodes()!=publishBase)return;if(dailyEdit()){txtLiveBase=publishBase;publishBase=slotCodes();}publishReady=true;autoDate=official;')
edit(main,'if(!publishReady){if(!manual)', 'if(!publishReady){if(dailyEdit()){publicationMessage("Projeto TXT antigo: salve a copia e reabra o TXT diario para estabelecer a base de publicacao.");return;}if(!manual)')
edit(main,'const int cutoff=automaticCutoff(loadedDate);auto plan=publicationPlan(publishBase,slotCodes(),!today&&!exists?publishBase:liveForPublication(live,publishPending,publishPrior),prot,today,cutoff);','const int cutoff=today?automaticCutoff(loadedDate)+1:0;auto plan=makePublishPlan(live,prot,today,exists,cutoff);')
edit(main,'auto verifyPlan=publicationPlan(publishBase,slotCodes(),!today&&!latestExists?publishBase:liveForPublication(latest,publishPending,publishPrior),latestProt,today,automaticCutoff(loadedDate));','auto verifyPlan=makePublishPlan(latest,latestProt,today,latestExists,today?automaticCutoff(loadedDate)+1:0);')
section(main,'        for(auto& [minute,items]:plan.changes)for(auto& code:items)','        QMap<int,QStringList> expected;',r'''        QHash<QString,const Track*> index;for(const auto& t:catalog)index.insert(q(t.token),&t);
        QHash<QString,int> names,stems;
        for(const auto& r:fresh.records())if(r.category!="COMERCIAL"){
            QFileInfo f(q(r.filename));++names[nameKey(f.fileName())];++stems[nameKey(f.completeBaseName())];
        }
        QMap<int,QStringList> serialized;
        for(auto& [minute,items]:plan.changes){
            // Carry forward only old unresolved references that already exist in the dated source.
            // Newly inserted unknowns are never accepted.
            auto oldTokens=metadata.contains(minute)?gradeTokens(metadata.value(minute).codes):std::vector<std::string>{};
            for(auto& code:items){
                auto output=verifiedTxtToken(code,fresh,index,names,stems);
                auto previous=std::find(oldTokens.begin(),oldTokens.end(),code);
                if(output.isEmpty()&&previous!=oldTokens.end()&&localTxtToken(code)){
                    const auto base=publishBase.find(minute);
                    if(base!=publishBase.end()&&std::count(base->second.begin(),base->second.end(),code)>=std::count(items.begin(),items.end(),code))output=q(code);
                }
                if(previous!=oldTokens.end())oldTokens.erase(previous);
                if(output.isEmpty()){publicationMessage("Não publicado: referência nova sem resolução segura às "+clockText(minute)+" — "+q(code));return;}
                serialized[minute]<<output;
            }
            if(items.empty())serialized[minute];
        }
''')
edit(main,'for(auto& [m,items]:plan.changes){QStringList list;for(auto& code:items)list<<q(code);expected[m]=list;if(!programs.contains(m))programs[m]=QString();}','for(auto& [m,items]:plan.changes){expected[m]=serialized.value(m);if(!programs.contains(m))programs[m]=blockNames.value(m);}')
# Keep unchanged TXT blocks unchanged. The verified daily file is authoritative.
section(main,'        for(auto it=expected.begin();it!=expected.end();++it){int m=it.key();','        QString text;for(auto it=expected.cbegin();', '        // No implicit rewrite of untouched source blocks.\n')
# Preserve an existing daily filename alias, rather than create a second competing file.
edit(main,'auto target=QDir(realGrade).filePath(filename);if(QFileInfo::exists(target)){','auto target=dailyGradeFile(loadedDate);if(target.isEmpty())target=QDir(realGrade).filePath(filename);if(QFileInfo::exists(target)){')
edit(main,'recordPublication(publishBase,publishPending,publishPrior,plan.changes,live);','if(dailyEdit()){txtLiveBase=live;for(auto& [m,items]:plan.changes)txtLiveBase[m]=items;}\n        recordPublication(publishBase,publishPending,publishPrior,plan.changes,live);')
# Prevent legacy identity sidecar from silently authorizing a changed project.
edit(main,'legacyDraft=true;return;}','legacyDraft=false;return;}')
edit(main,'state->setText(result==1?"Programação oficial — somente leitura na origem":"Fonte alternativa — edição local; publicação bloqueada até conciliar com GRADE oficial");','state->setText(result==1?"GRADE oficial carregada — publicação via TXT":dailyEdit()?"TXT diário carregado — publicação protegida disponível":"Modelo semanal — publicação de nova data");')
edit(main,'Catarina Maker | 1.0.4 — GRADE por hora','Catarina Maker | 1.0.5 — GRADE por hora')
edit('CMakeLists.txt','project(CatarinaMaker VERSION 1.0.4 LANGUAGES CXX)','project(CatarinaMaker VERSION 1.0.5 LANGUAGES CXX)')
# Regression: identity-aware conflict checks and cutoff using the existing tested publication engine.
test=r'''
#include "publication_plan.hpp"
#include "publication_progress.hpp"
#include <iostream>
int main(){
    using namespace maker;
    CodeBlocks base{{600,{"MAKERID:A"}},{720,{"MAKERID:B"}},{840,{"KEEP"}}};
    auto draft=base;draft[600]={"BAD"};draft[720]={"MAKERID:C"};
    auto plan=publicationPlan(base,draft,base,{},true,601);
    if(!plan.error.empty()||!plan.ignored.contains(600)||plan.changes.size()!=1||plan.changes.at(720)!=draft[720])return 1;
    auto live=base;live[720]={"MAKERID:D"};
    if(publicationPlan(base,draft,live,{},true,601).error.empty())return 2;
    auto sealed=publicationPlan(base,draft,base,{720},true,601);
    if(!sealed.changes.empty())return 3;
    CodeBlocks pending,prior;recordPublication(base,pending,prior,plan.changes,base);
    auto confirmation=reconcilePending(pending,prior,live,{});
    if(confirmation.confirmed||pending.empty())return 4;
    live[720]={"MAKERID:C"};confirmation=reconcilePending(pending,prior,live,{});
    if(confirmation.confirmed!=1||!pending.empty())return 5;
    std::cout<<"Identity, cutoff, conflict and acknowledgment preserved\n";
}
'''
(p/'tests/publication_identity_test.cpp').write_text(test,encoding='utf-8')
with (p/'CMakeLists.txt').open('a',encoding='utf-8') as f:
    f.write('''
add_executable(publication_identity_test tests/publication_identity_test.cpp)
target_include_directories(publication_identity_test PRIVATE src)
add_test(NAME maker_publication_identity COMMAND publication_identity_test)
''')
