from pathlib import Path
import sys
p=Path(sys.argv[1])
def edit(file,old,new,count=1):
    f=p/file;s=f.read_text(encoding='utf-8')
    if s.count(old)!=count: raise RuntimeError(f'{file}: expected {count}, got {s.count(old)}: {old[:120]}')
    f.write_text(s.replace(old,new),encoding='utf-8')
def section(file,start,end,new):
    f=p/file;s=f.read_text(encoding='utf-8');a=s.index(start);b=s.index(end,a);f.write_text(s[:a]+new+s[b:],encoding='utf-8')
main='src/main.cpp'
(p/'src/catalog_fast_index.hpp').write_text(r'''#pragma once
#include "core.hpp"
#include <unordered_map>
#include <unordered_set>
namespace maker {
// Non-owning index. Rebuild immediately after replacing the owning vector.
class CatalogFastIndex {
    std::unordered_map<std::string,const Track*> tokens_;
    std::unordered_set<std::string> pools_;
public:
    void rebuild(const std::vector<Track>& catalog){
        tokens_.clear();pools_.clear();tokens_.reserve(catalog.size());
        for(const auto& t:catalog){
            tokens_.emplace(t.token,&t);
            pools_.insert(t.category);
            if(!t.originalCode.empty())pools_.insert("@RODIZIO:"+t.originalCode);
        }
    }
    const Track* find(const std::string& token)const{
        auto i=tokens_.find(token);return i==tokens_.end()?nullptr:i->second;
    }
    bool hasPool(const std::string& source)const{return pools_.contains(source);}
};
}
''',encoding='utf-8')
edit(main,'#include "source_identity.hpp"','#include "source_identity.hpp"\n#include "catalog_fast_index.hpp"')
edit(main,'std::vector<Track> catalog; std::vector<Slot> slots_;',r'''std::vector<Track> catalog; std::vector<Slot> slots_;
    CatalogFastIndex fastIndex;
    QHash<QString,const Track*> cachedPaths,exactAudioNames,foldedAudioNames;
    void rebuildCatalogIndexes(){
        fastIndex.rebuild(catalog);
        cachedPaths.clear();exactAudioNames.clear();foldedAudioNames.clear();
        cachedPaths.reserve(catalog.size());exactAudioNames.reserve(catalog.size()*2);foldedAudioNames.reserve(catalog.size()*2);
        auto add=[](auto& map,const QString& key,const Track* t){
            if(map.contains(key)){if(map.value(key)!=t)map[key]=nullptr;}
            else map.insert(key,t);
        };
        for(const auto& t:catalog){
            if(t.path.empty())continue;
            if(isAudio(&t))add(cachedPaths,pathKey(q(t.path)),&t);
            QFileInfo f(q(t.path));
            for(auto n:{f.fileName(),f.completeBaseName()}){
                add(exactAudioNames,n,&t);add(foldedAudioNames,nameKey(n),&t);
            }
        }
    }
    const Track* trackByToken(const std::string& token)const{return fastIndex.find(token);}''')
edit(main,'catalog=std::move(next);','catalog=std::move(next);rebuildCatalogIndexes();',2)
# All original lookups with the member catalogue are read-only; the only two
# catalogue replacements above rebuild the index before any further use.
f=p/main;s=f.read_text(encoding='utf-8');s=s.replace('lookup(catalog,','trackByToken(');f.write_text(s,encoding='utf-8')
section(main,'    const Track* resolveTrack(QString raw) const {','    void repairSlots(',r'''    const Track* resolveTrack(QString raw) const {
        if(auto t=trackByToken(u(raw)))return t;
        if(auto t=trackByToken(u(raw.toUpper())))return t;
        if(raw.startsWith('[')&&raw.endsWith(']'))raw=raw.mid(1,raw.size()-2).replace("\\]","]");
        if(raw.startsWith("TXT:",Qt::CaseInsensitive))return nullptr;
        return exactAudioNames.contains(raw)?exactAudioNames.value(raw):foldedAudioNames.value(nameKey(raw));
    }
''')
section(main,'    QHash<QString,const Track*> pathIndex() const {','    QString operationalToken(',r'''    const QHash<QString,const Track*>& pathIndex() const {return cachedPaths;}
''')
edit(main,'std::any_of(catalog.begin(),catalog.end(),[&](const Track& tr){return matchesSource(tr,s.source);})','fastIndex.hasPool(s.source)')
# No whole-catalog media reads. Keep official and cached durations; only inspect
# the first 32 unknown physical files belonging to the open date.
edit(main,'for(const auto& slot:slots_)if(slot.officialSeconds<=0)add(trackByToken(slot.token));for(const auto& t:catalog)add(&t);',r'''        if(!settings.value("performance/limitedDuration",true).toBool())return;
        if(!loadedDate.isValid())return;
        const int cutoff=automaticCutoff(loadedDate);
        for(const auto& slot:slots_){
            if(candidates.size()>=32)break;
            if(slot.minute>=cutoff&&slot.officialSeconds<=0)add(trackByToken(slot.token));
        }
        for(const auto& slot:slots_){
            if(candidates.size()>=32)break;
            if(slot.minute<cutoff&&slot.officialSeconds<=0)add(trackByToken(slot.token));
        }
        probeTimer->stop();probeQueue.clear();probing.clear();probe->setSource(QUrl());
        if(candidates.isEmpty())return;''')
edit(main,'durationRefresh->start(180);','durationRefresh->start(750);')
edit(main,'void restoreDayView(){auto v=dayViews.value(loadedDate);refresh(v.row);','void restoreDayView(){auto v=dayViews.value(loadedDate);refresh(v.row);if(realCatalog){auto day=loadedDate;QTimer::singleShot(1500,this,[this,day]{if(loadedDate==day&&!rendering&&!gradeDrag)scanDurations();});}')
edit(main,'if(!catalog.empty()){musicalPanel->sourceChanged(true);if(realCatalog)QTimer::singleShot(10000,this,[this]{scanDurations();});}','if(!catalog.empty())musicalPanel->sourceChanged(true);')
edit(main,'if(!connectingAtStartup)scanDurations();','if(!connectingAtStartup)QTimer::singleShot(1500,this,[this]{scanDurations();});')
# Keep manual musical analysis available. Only change the implicit default,
# not a previously explicitly stored user preference.
f=p/'src/music_panel.hpp';s=f.read_text(encoding='utf-8')
if 'value("musical/auto",true)' not in s:raise RuntimeError('musical default absent')
s=s.replace('value("musical/auto",true)','value("musical/auto",false)')
f.write_text(s,encoding='utf-8')
# Provide a visible switch to stop even limited duration probing.
edit(main,'appearanceLayout->addWidget(show);appearanceLayout->addWidget(showCodeBox);',r'''appearanceLayout->addWidget(show);appearanceLayout->addWidget(showCodeBox);
    auto limitedDuration=new QCheckBox("Consultar duração desconhecida somente na GRADE aberta");
    limitedDuration->setChecked(settings.value("performance/limitedDuration",true).toBool());
    appearanceLayout->addWidget(limitedDuration);
    connect(limitedDuration,&QCheckBox::toggled,this,[this](bool on){
        settings.setValue("performance/limitedDuration",on);
        if(!on){++durationScanGeneration;probeQueue.clear();probing.clear();if(probeTimer)probeTimer->stop();if(probe)probe->setSource(QUrl());}
        else QTimer::singleShot(0,this,[this]{scanDurations();});
    });''')
# Collect wall-clock phase timings using the existing local startup log.
edit(main,'startupLog("Cadastro lido; aplicando acervo");','startupLog("Cadastro lido; aplicando acervo e indices");')
edit(main,'Catarina Maker | 1.0.5 — GRADE por hora','Catarina Maker | 1.0.6 — GRADE por hora')
edit('CMakeLists.txt','project(CatarinaMaker VERSION 1.0.5 LANGUAGES CXX)','project(CatarinaMaker VERSION 1.0.6 LANGUAGES CXX)')
(p/'tests/catalog_fast_index_test.cpp').write_text(r'''
#include "catalog_fast_index.hpp"
#include <iostream>
int main(){
    using namespace maker;
    std::vector<Track> c;c.reserve(39000);
    for(int i=0;i<39000;++i){
        Track t;t.token="ID"+std::to_string(i);t.category=i%2?"VINHETA":"MUSICA";t.originalCode=i%2?"VCM":t.token;c.push_back(std::move(t));
    }
    CatalogFastIndex index;index.rebuild(c);
    for(int i=0;i<39000;++i)if(index.find("ID"+std::to_string(i))!=&c[i])return 1;
    if(!index.hasPool("MUSICA")||!index.hasPool("@RODIZIO:VCM")||index.hasPool("AUSENTE")||index.find("AUSENTE"))return 2;
    std::vector<Track> replacement(1);replacement[0].token="NEW";replacement[0].category="NEWS";
    c=std::move(replacement);index.rebuild(c);
    if(index.find("ID0")||index.hasPool("MUSICA")||index.find("NEW")!=&c[0])return 3;
    std::cout<<"39000 identities, pool lookup and catalog replacement passed\n";
}
''',encoding='utf-8')
with (p/'CMakeLists.txt').open('a',encoding='utf-8') as f:
    f.write('''
add_executable(catalog_fast_index_test tests/catalog_fast_index_test.cpp)
target_include_directories(catalog_fast_index_test PRIVATE src)
add_test(NAME maker_catalog_fast_index COMMAND catalog_fast_index_test)
''')
