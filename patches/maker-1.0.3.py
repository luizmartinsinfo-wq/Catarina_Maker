from pathlib import Path
import sys
p=Path(sys.argv[1])
def edit(file,old,new):
    path=p/file
    s=path.read_text(encoding='utf-8')
    if s.count(old)!=1: raise RuntimeError(f'{file}: expected one anchor: {old[:120]} ({s.count(old)})')
    path.write_text(s.replace(old,new,1),encoding='utf-8')
main='src/main.cpp'
edit('src/core.hpp','std::string folderId; };','std::string folderId; std::string originalCode; };')
edit('src/official/dailyrepository.hpp','        QString generation;','        QString generation;\n        QMap<QString,QString> dayGenerations;')
edit('src/official/dailyrepository.hpp','#include <QSet>','#include <QSet>\n#include <QMap>')
edit('src/official/dailyrepository.cpp','    loaded.generation=generation;','''    loaded.generation=generation;
    for(const auto& value:manifest.value("dates").toArray()){
        const auto date=value.toString();
        loaded.dayGenerations.insert(date,schema==5?manifest.value("dayGenerations").toObject().value(date).toString():generation);
    }''')
header=r'''
#pragma once
#include <string>
#include <algorithm>
#include <cctype>
namespace maker {
inline bool datedGradeStem(std::string stem,const std::string& date){
    if(date.size()!=10)return false;
    std::transform(stem.begin(),stem.end(),stem.begin(),[](unsigned char c){return char(std::toupper(c));});
    const auto shortDate=date.substr(0,6)+date.substr(8);
    return stem==date||stem=="GRADE"+date||stem==shortDate||stem=="GRADE"+shortDate;
}
inline std::string recordToken(const std::string& code,const std::string& id,bool repeated){
    return repeated?"MAKERID:"+id:code;
}
}
'''
(p/'src/source_identity.hpp').write_text(header,encoding='utf-8')
edit(main,'#include "grade_tokens.hpp"','#include "grade_tokens.hpp"\n#include "source_identity.hpp"')
edit(main,'QString origin; QHash<QString,qint64>', 'QString origin,originFile; bool alternateSource=false; QMap<int,QString> sourceNames; QHash<QString,qint64>')
edit(main,'    void loadBlockNames(){blockNames.clear();if(!realCatalog||!loadedDate.isValid())return;', '''    void loadBlockNames(){blockNames.clear();if(!realCatalog||!loadedDate.isValid())return;
        if(!sourceNames.isEmpty()){blockNames=sourceNames;return;}
        if(alternateSource)return;''')
# Keep all non-commercial records, with a stable internal identity for each member of a repeated code.
edit(main,'        auto& nextFolders=result.folders;','''        auto& nextFolders=result.folders;
        QHash<QString,int> counts;
        for(const auto& r:c.records())++counts[q(r.code)];''')
edit(main,'            QString code=q(r.code);if(codes.contains(code)){++duplicates;continue;}codes.insert(code);','''            QString code=q(r.code);if(counts.value(code)>1)++duplicates;''')
edit(main,'next.push_back({r.code,u(cat),u(art),u(title),u(path),r.category=="MUSICA",u(art.toCaseFolded()),u(title.toCaseFolded()),folder?u("registered:"+q(folder->id)):std::string()});','''next.push_back({recordToken(r.code,r.id,counts.value(code)>1),u(cat),u(art),u(title),u(path),r.category=="MUSICA",u(art.toCaseFolded()),u(title.toCaseFolded()),folder?u("registered:"+q(folder->id)):std::string(),r.code});''')
edit(main,'Códigos de áudio repetidos: %2 (mantida a primeira ocorrência)','Áudios com códigos compartilhados: %2 (todos preservados; publicação individual ambígua bloqueada)')
edit(main,'name+" "+q(t.token)+" "+q(t.category)','name+" "+q(t.originalCode.empty()?t.token:t.originalCode)+" "+q(t.category)')
edit(main,'name+" | "+libraryFolders.value(id).name+" | "+q(t->token)+"\\n"+q(t->path)','name+" | "+libraryFolders.value(id).name+" | "+q(t->originalCode.empty()?t->token:t->originalCode)+"\\n"+q(t->path)')
# Real-code display, and explicit diagnosis without guessing between multiple files.
edit(main,'    void itemMenu(int i,const QPoint& global){','''    QString displayCode(const Slot& slot,const Track* track=nullptr) const {
        return track&&!track->originalCode.empty()?q(track->originalCode):q(slot.token.empty()?slot.source:slot.token);
    }
    void audioProperties(int i){
        if(i<0||i>=int(slots_.size()))return;
        const auto& slot=slots_[i];
        const auto* exact=lookup(catalog,slot.token);
        const QString code=displayCode(slot,exact);
        const QString recorded=q(slot.officialPath);
        QStringList candidates;int count=0;
        for(const auto& t:catalog)if(q(t.originalCode.empty()?t.token:t.originalCode).compare(code,Qt::CaseInsensitive)==0){
            ++count;if(candidates.size()<20)candidates<<q(t.path);
        }
        if(!exact&&count==0)exact=resolveTrack(q(slot.token));
        const QString path=!recorded.isEmpty()?mappedAudioPath(recorded):exact?q(exact->path):QString();
        QString reason;
        if(q(slot.officialTitle).contains("AUDIO AUSENTE",Qt::CaseInsensitive)||q(slot.officialTitle).contains("ÁUDIO AUSENTE",Qt::CaseInsensitive))
            reason="O JSON operacional registrou este item como ausente. A referência não foi substituída automaticamente. ";
        if(!path.isEmpty())reason+=QFileInfo(path).isFile()&&QFileInfo(path).isReadable()?"Arquivo acessível neste computador.":"Arquivo não localizado ou sem permissão de leitura.";
        else if(count>1)reason+="Código compartilhado: "+QString::number(count)+" registros; não é possível determinar qual será escolhido sem a resolução da Automação.";
        else if(count==0)reason+="Nenhum registro de áudio identificado para este código/nome no acervo atual; pode ser um comando ou categoria.";
        else reason+="Registro localizado no acervo; o caminho original do item não consta na GRADE.";
        const QString detail="Data: "+loadedDate.toString("dd/MM/yyyy")+" | Horário: "+clockText(slot.minute)
            +"\\nOrigem: "+origin+"\\nArquivo de origem: "+(originFile.isEmpty()?QString("Não registrado (projeto antigo)"):originFile)
            +"\\nCódigo: "+code+"\\nTítulo registrado: "+q(slot.officialTitle)
            +"\\nCaminho registrado: "+recorded+"\\nCaminho consultado: "+path
            +"\\nDiagnóstico: "+reason+"\\n\\nRegistros com o mesmo código: "+QString::number(count)+"\\n"+candidates.join("\\n");
        QDialog dialog(this);dialog.setWindowTitle("Propriedades do áudio");dialog.resize(690,370);
        auto layout=new QVBoxLayout(&dialog);auto text=new QPlainTextEdit(detail);text->setReadOnly(true);layout->addWidget(text);
        auto buttons=new QHBoxLayout;layout->addLayout(buttons);button(buttons,"Copiar propriedades",[detail]{QApplication::clipboard()->setText(detail);});buttons->addStretch();
        button(buttons,"Fechar",[&dialog]{dialog.accept();});dialog.exec();
    }
    void itemMenu(int i,const QPoint& global){''')
edit(main,'syncCards(i);QMenu menu;auto cue=','syncCards(i);QMenu menu;auto properties=menu.addAction("Propriedades do áudio");menu.addSeparator();auto cue=')
edit(main,'auto act=menu.exec(global);if(!act)return;if(act==cut','auto act=menu.exec(global);if(!act)return;if(act==properties){audioProperties(i);return;}if(act==cut')
edit(main,'QString code=q(v.token.empty()?v.source:v.token);QString detail=','QString code=displayCode(v,t);QString detail=')
edit(main,'item->setToolTip(audioName(v,t)+" | "+code);','item->setToolTip(audioName(v,t)+" | "+code+"\\nOrigem: "+origin+"\\n"+originFile+"\\nBotão direito: Propriedades do áudio");')
edit(main,'name,q(s.token),s.locked?','name,displayCode(s,rowVisuals[i].track),s.locked?')
# Load exact provenance from the verified manifest, not a second unverified read.
edit(main,'if(projection.dateExists){origin="GRADE OFICIAL • "+official.generation.left(8);return 1;}','''if(projection.dateExists){
            origin="GRADE OFICIAL • "+official.generation.left(8);
            originFile=QDir(base).filePath("programacao_diaria/geracoes/"+official.dayGenerations.value(day.toString(Qt::ISODate),official.generation)+"/"+day.toString(Qt::ISODate)+".json");
            sourceNames.clear();for(const auto* block:projection.blocks)sourceNames.insert(block->minuteOfDay,q(block->label));
            return 1;
        }''')
# Explicit TXT source and weekly source: no silent fallback, no publication without verified official baseline.
path=p/main
s=path.read_text(encoding='utf-8')
start=s.index('    bool readRealDay(')
end=s.index('    void loadCatalog()',start)
s=s[:start]+r'''    bool readRealDay(QDate day,std::vector<Slot>& next,std::set<int>& times,int mode=0){
        auto read=catarina::txt::readWindow(nativePath(realGrade),{},u(day.toString("yyyy-MM-dd")),1,mode!=3);
        if(!read.errors.empty()||read.blocks.empty()){warn("GRADE: "+realGrade+"\nData: "+day.toString("dd/MM/yyyy")+"\n"+(read.errors.empty()?QString("Nenhum arquivo GRADE encontrado."):q(read.errors.front())));return false;}
        const auto file=q(read.blocks.front().sourceFile);
        const bool daily=datedGradeStem(u(QFileInfo(file).completeBaseName()),u(day.toString("dd-MM-yyyy")));
        if(mode==2&&!daily){warn("Não existe TXT diário para esta data.\nO modelo semanal não foi carregado.\nPasta: "+realGrade);return false;}
        if(mode==3&&daily){warn("O leitor não retornou um modelo semanal. Nenhuma alteração foi feita.");return false;}
        QSet<QString> cats;QHash<QString,int> counts;
        for(const auto& t:catalog){cats.insert(q(t.category));if(!t.originalCode.empty())++counts[q(t.originalCode)];}
        QMap<int,QString> names;
        for(const auto& b:read.blocks){
            times.insert(b.minuteOfDay);names.insert(b.minuteOfDay,q(b.program));
            for(auto& token:gradeTokens(b.codes)){
                auto raw=q(token);auto code=raw.toUpper();if(code=="PAUSA"){raw="@PAUSA";code=raw;}
                const bool repeated=counts.value(code)>1;
                auto t=repeated?nullptr:resolveTrack(raw);
                const bool cat=!repeated&&!t&&cats.contains(code);
                auto stored=cat?u(code):t?t->token:u(raw);
                Slot v{b.minuteOfDay,stored,cat?std::string():stored,cat,!cat};
                if(repeated){v.source=u(raw);v.token=u(raw);v.officialTitle=u("RODÍZIO — "+raw+" ("+QString::number(counts.value(code))+" áudios)");}
                next.push_back(std::move(v));
            }
        }
        origin=daily?"TXT DIÁRIO":"MODELO SEMANAL";
        originFile=QFileInfo(file).absoluteFilePath();sourceNames=names;
        // Do not draw a replacement when the user is inspecting an explicit source.
        if(!daily&&mode==0)draw(next,catalog,rules(),rng,-1,automaticCutoff(day));
        return true;
    }
'''+s[end:]
path.write_text(s,encoding='utf-8')
edit(main,'    void openDate(bool forceModel=false,bool forceOfficial=false){','    void openDate(bool forceModel=false,bool forceOfficial=false,int sourceMode=0){')
edit(main,'if(forceOfficial&&QMessageBox::question(this,"Recarregar GRADE oficial","Recarregar a programação salva pelo Automação? O projeto local atual será preservado em uma cópia separada.")!=QMessageBox::Yes)return;', '''if(forceOfficial&&QMessageBox::question(this,"Carregar origem da GRADE","Carregar "+QString(sourceMode==2?"o TXT diário":sourceMode==3?"o modelo semanal":"o JSON operacional")+"? O projeto local será preservado em uma cópia separada.")!=QMessageBox::Yes)return;''')
edit(main,'QString error;auto previousOrigin=origin;int result=forceModel?0:readOfficialDay(d,next,times,error);','''QString error;auto previousOrigin=origin;auto previousFile=originFile;auto previousNames=sourceNames;
            int result=(forceModel||sourceMode>=2)?0:readOfficialDay(d,next,times,error);''')
edit(main,'if(result<0|| (forceOfficial&&result!=1))','if(result<0|| (forceOfficial&&sourceMode<2&&result!=1))')
edit(main,'if(!forceModel&&d==QDate::currentDate()&&!QFileInfo(QDir(realGrade).filePath(d.toString("dd-MM-yyyy")+".txt")).isFile())','if(!forceModel&&sourceMode==0&&d==QDate::currentDate()&&!QFileInfo(QDir(realGrade).filePath(d.toString("dd-MM-yyyy")+".txt")).isFile())')
edit(main,'if(!readRealDay(d,next,times)){','if(!readRealDay(d,next,times,forceModel?3:sourceMode)){')
edit(main,'origin=previousOrigin;warn("Não foi possível preservar o projeto anterior. Recarga cancelada.");','origin=previousOrigin;originFile=previousFile;sourceNames=previousNames;warn("Não foi possível preservar o projeto anterior. Recarga cancelada.");')
edit(main,'slots_=std::move(next);blockMinutes=std::move(times);rememberBlockMinutes(blockMinutes,slots_);loadedDate=d;loadBlockNames();initPublication(false,result==1);dirty=result==0;','''slots_=std::move(next);blockMinutes=std::move(times);rememberBlockMinutes(blockMinutes,slots_);loadedDate=d;
            alternateSource=result!=1;
            if(alternateSource&&autoPublish)autoPublish->setChecked(false);
            loadBlockNames();initPublication(false,result==1);dirty=false;''')
edit(main,'state->setText(result==1?"Programação oficial — somente leitura na origem":"Fonte alternativa — projeto local");','state->setText(result==1?"Programação oficial — somente leitura na origem":"Fonte alternativa — edição local; publicação bloqueada até conciliar com GRADE oficial");state->setToolTip(originFile);')
# Save provenance and alternative-source guard in the draft itself. Old drafts continue through the existing safeguards.
edit(main,'for(auto line:text.split(\'\\n\')){if(line.endsWith(\'\\r\'))line.chop(1);if(draft&&line.startsWith("# BLOCO "))','''QString draftOrigin,draftFile;bool draftAlternative=false;
        QMap<int,QString> draftNames;
        for(auto line:text.split('\\n')){if(line.endsWith('\\r'))line.chop(1);
            if(draft&&line.startsWith("# ORIGEM ")){draftOrigin=QString::fromUtf8(QByteArray::fromBase64(line.mid(9).toLatin1()));continue;}
            if(draft&&line.startsWith("# ARQUIVO ")){draftFile=QString::fromUtf8(QByteArray::fromBase64(line.mid(10).toLatin1()));continue;}
            if(draft&&line=="# FONTE_ALTERNATIVA 1"){draftAlternative=true;continue;}
            if(draft&&line.startsWith("# NOME ")){int m=minutes(line.mid(7,5));if(m>=0)draftNames.insert(m,QString::fromUtf8(QByteArray::fromBase64(line.mid(13).toLatin1())));continue;}
            if(draft&&line.startsWith("# BLOCO "))''')
edit(main,'loadedDate=d;loadBlockNames();initPublication(draft,false);origin=draft?"PROJETO LOCAL":"MODELO SEMANAL";','''loadedDate=d;alternateSource=draftAlternative;originFile=draft?draftFile:file;sourceNames=draftNames;
        if(alternateSource&&autoPublish)autoPublish->setChecked(false);
        loadBlockNames();initPublication(draft,false);origin=draft?(draftOrigin.isEmpty()?QString("PROJETO LOCAL"):QString("PROJETO LOCAL • base ")+draftOrigin):QString("MODELO SEMANAL");''')
edit(main,'QString text="# Catarina Maker R01 - projeto local\\n";for(int m:blockMinutes)','''QString text="# Catarina Maker R01 - projeto local\\n";
        QString savedOrigin=origin;const QString prefix="PROJETO LOCAL • base ";if(savedOrigin.startsWith(prefix))savedOrigin.remove(0,prefix.size());
        text+="# ORIGEM "+QString::fromLatin1(savedOrigin.toUtf8().toBase64())+"\\n# ARQUIVO "+QString::fromLatin1(originFile.toUtf8().toBase64())+"\\n";
        if(alternateSource)text+="# FONTE_ALTERNATIVA 1\\n";
        for(auto it=blockNames.cbegin();it!=blockNames.cend();++it)text+="# NOME "+clockText(it.key())+" "+QString::fromLatin1(it.value().toUtf8().toBase64())+"\\n";
        for(int m:blockMinutes)''')
edit(main,'publishData=QDir::cleanPath(dailyPath->text().trimmed());if(!realCatalog)return;','publishData=QDir::cleanPath(dailyPath->text().trimmed());if(!realCatalog||alternateSource)return;')
edit(main,'    void publishGrade(bool manual){','''    void publishGrade(bool manual){
        if(alternateSource){publicationMessage("Não publicado: origem TXT/modelo em conferência local. Recarregue a GRADE oficial e concilie as alterações antes de publicar.");return;}''')
edit(main,'button(nav,"Recarregar GRADE oficial",[this]{reloadOfficial();});','''button(nav,"Recarregar GRADE oficial",[this]{reloadOfficial();});
        auto sourceButton=new QPushButton("Origem da GRADE");nav->addWidget(sourceButton);auto sourceMenu=new QMenu(sourceButton);sourceButton->setMenu(sourceMenu);
        sourceMenu->addAction("JSON operacional da Automação",[this]{reloadOfficial();});
        sourceMenu->addAction("TXT diário da data",[this]{if(realCatalog)openDate(false,true,2);else warn("Conecte primeiro o acervo oficial.");});
        sourceMenu->addAction("Modelo semanal (sem sorteio)",[this]{if(realCatalog)openDate(false,true,3);else warn("Conecte primeiro o acervo oficial.");});
        sourceMenu->addAction("Mostrar arquivo de origem",[this]{QMessageBox::information(this,"Origem da GRADE",origin+"\\n"+(originFile.isEmpty()?QString("Arquivo de origem não registrado."):originFile));});''')
edit(main,'Catarina Maker | 1.0.2 — GRADE por hora','Catarina Maker | 1.0.3 — GRADE por hora')
edit('CMakeLists.txt','project(CatarinaMaker VERSION 1.0.2 LANGUAGES CXX)','project(CatarinaMaker VERSION 1.0.3 LANGUAGES CXX)')
test=r'''
#include "source_identity.hpp"
#include "core.hpp"
#include <iostream>
int main(){
    using namespace maker;
    if(!datedGradeStem("11-12-2026","11-12-2026")||!datedGradeStem("Grade11-12-26","11-12-2026")||!datedGradeStem("11-12-26","11-12-2026")||datedGradeStem("SEX","11-12-2026")||datedGradeStem("10-12-2026","11-12-2026"))return 1;
    auto a=recordToken("9DAD","ID-A",true),b=recordToken("9DAD","ID-B",true);
    if(a==b||a=="9DAD"||recordToken("M1","ID-C",false)!="M1")return 2;
    std::vector<Track> tracks={{a,"MUSIC","A","A","a.mp3",true,"","","","9DAD"},{b,"MUSIC","B","B","b.mp3",true,"","","","9DAD"}};
    if(!lookup(tracks,a)||!lookup(tracks,b)||lookup(tracks,"9DAD")||lookup(tracks,b)->path!="b.mp3")return 3;
    std::cout<<"Source and repeated audio identity checks passed\n";
}
'''
(p/'tests/source_identity_test.cpp').write_text(test,encoding='utf-8')
with (p/'CMakeLists.txt').open('a',encoding='utf-8') as f:
    f.write('''
add_executable(source_identity_test tests/source_identity_test.cpp)
target_include_directories(source_identity_test PRIVATE src)
add_test(NAME maker_source_identity COMMAND source_identity_test)
''')
