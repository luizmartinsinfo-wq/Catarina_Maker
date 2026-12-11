from pathlib import Path
import sys
p=Path(sys.argv[1])
def edit(file, replacements):
    path=p/file
    s=path.read_text(encoding='utf-8')
    for old,new in replacements:
        if s.count(old)!=1: raise RuntimeError(f'{file}: expected exactly one anchor: {old[:150]}')
        s=s.replace(old,new,1)
    path.write_text(s,encoding='utf-8')
edit('src/automacao/audio_catalog.cpp',[
    ('"HORA_CERTA","OUTRO"}','"HORA_CERTA","GERAL","OUTRO"}'),
    ('''if(code.size()<2 || code.size()>16) return false;
    if(code[0]<'A'||code[0]>'Z') return false;''','''if(code.empty() || code.size()>16) return false;
    const auto first=code.front();
    if(!((first>='A'&&first<='Z')||(first>='0'&&first<='9'))) return false;'''),
    ('if(category=="COMERCIAL")return mapCode || provisional;','if(category=="COMERCIAL")return true;'),
])
edit('src/official/dailyrepository.cpp',[
    ('if((schema!=3 && schema!=4) || !validGeneration(generation) ||','''const auto refs=manifest.value("dayGenerations").toObject();
    if((schema!=3 && schema!=4 && schema!=5) || !validGeneration(generation) ||
       !manifest.value("dates").isArray() || !manifest.value("sha256").isObject() ||
       (schema==5 && (!manifest.value("dayGenerations").isObject() || refs.size()!=dates.size())) ||'''),
    ('''        QByteArray bytes;
        if(!readLimited(base+"/geracoes/"+generation+"/"+date+".json",''','''        const auto dayGeneration=schema==5?refs.value(date).toString():generation;
        if(!validGeneration(dayGeneration)){error="Referencia de geracao invalida: "+date;return Status::Invalid;}
        QByteArray bytes;
        if(!readLimited(base+"/geracoes/"+dayGeneration+"/"+date+".json",'''),
    ('day.value("schema").toInt()!=schema','day.value("schema").toInt()!=(schema==5?4:schema)'),
    ('day.value("generation").toString()!=generation','day.value("generation").toString()!=dayGeneration'),
    ('if(schema==4) {','if(schema>=4) {'),
    ('const QString reconstructedHash=digest(QJsonDocument(state).toJson(QJsonDocument::Compact));','''const QJsonObject refState{{"dates",manifest.value("dates")},{"sha256",manifest.value("sha256")},
        {"dayGenerations",manifest.value("dayGenerations")},{"syncManaged",manifest.value("syncManaged")},
        {"sourceFingerprint",manifest.value("sourceFingerprint")}};
    const QString reconstructedHash=digest(QJsonDocument(schema==5?refState:state).toJson(QJsonDocument::Compact));'''),
])
edit('tests/official_snapshot_test.cpp',[
    ('''    std::cout<<"PASS: official day order''','''    // Schema 5 references a day from an older generation, as in Automation 1.0.17.
    manifest.insert("schema",5);manifest.insert("generation","beef-5678");
    manifest.insert("dayGenerations",QJsonObject{{day,gen}});
    QJsonObject refState{{"dates",manifest.value("dates")},{"sha256",manifest.value("sha256")},
        {"dayGenerations",manifest.value("dayGenerations")},{"syncManaged",manifest.value("syncManaged")},
        {"sourceFingerprint",manifest.value("sourceFingerprint")}};
    manifest.insert("stateHash",digest(json(refState)));
    CHECK(write(manifestPath,json(manifest)));
    CHECK(DailyRepository::load(tmp.path(),result,error)==DailyRepository::Status::Loaded);
    CHECK(result.generation=="beef-5678");
    CHECK(write(dayFile,bytes+" "));
    CHECK(DailyRepository::load(tmp.path(),result,error)==DailyRepository::Status::Invalid);
    CHECK(write(dayFile,bytes));
    manifest.insert("dayGenerations",QJsonObject{{day,"../outside"}});
    CHECK(write(manifestPath,json(manifest)));
    CHECK(DailyRepository::load(tmp.path(),result,error)==DailyRepository::Status::Invalid);
    std::cout<<"PASS: official day order'''),
])
edit('src/main.cpp',[
    ('''    void detectStudio(){
        const QString org="Radio Catarina FM", app="Catarina Automacao FM Qt R21Z18F TTS UNIFICADO";''','''    bool resolveStudioPaths(bool explicitLocal){
        // The current Automation intentionally retains its original Qt identity.
        const QString org="Radio Catarina FM", app="Catarina Automacao FM Qt R21Z18F TTS UNIFICADO";'''),
    ('''        QString found; for(const auto& p:QStringList{local,roaming})if(hasRealCatalog(p)){found=p;break;}
        if(!found.isEmpty())root->setText(found);
        if(QFileInfo(QDir(roaming).filePath("programacao_diaria/manifest.json")).isFile())dailyPath->setText(roaming);
        settings.setValue("officialData",dailyPath->text());
        const auto g=studio.value("txt/gradeFolder").toString().trimmed();
        if(!g.isEmpty())gradePath->setText(g);
        QMessageBox::information(this,"Detectar Automação",QString("Cadastro: %1\\nGRADE TXT: %2\\nProgramação operacional: %3\\n\\nConfira os caminhos e clique em Conectar.").arg(found.isEmpty()?QString("não localizado"):found,g.isEmpty()?QString("não localizada"):g,dailyPath->text()));
    }''','''        const bool existing=hasRealCatalog(root->text()) && QFileInfo(gradePath->text()).isDir() &&
            QFileInfo(QDir(dailyPath->text()).filePath("programacao_diaria/manifest.json")).isFile();
        const auto configured=root->text().trimmed();
        const bool sample=QDir::cleanPath(configured)==QDir::cleanPath(QCoreApplication::applicationDirPath()+"/exemplo");
        // Respect working explicit network paths. Do not guess a legacy backup.
        if(!explicitLocal && existing)return true;
        if(!explicitLocal && !configured.isEmpty() && !sample &&
           !configured.contains(org,Qt::CaseInsensitive) && !hasRealCatalog(configured))return false;
        if(!explicitLocal && hasRealCatalog(configured) &&
           QDir::cleanPath(configured).compare(QDir::cleanPath(local),Qt::CaseInsensitive)!=0 &&
           QDir::cleanPath(configured).compare(QDir::cleanPath(roaming),Qt::CaseInsensitive)!=0)return false;
        QString found; for(const auto& path:QStringList{local,roaming})if(hasRealCatalog(path)){found=path;break;}
        if(found.isEmpty())return false;
        QString g=studio.value("txt/gradeFolder").toString().trimmed();
        if(!QFileInfo(g).isDir()){
            for(const auto& path:QStringList{QString("C:/Catarina Automação FM/GRADES"),QString("C:/Catarina Automacao FM/GRADES")})
                if(QFileInfo(path).isDir()){g=path;break;}
        }
        if(!QFileInfo(g).isDir() || !QFileInfo(QDir(roaming).filePath("programacao_diaria/manifest.json")).isFile())return false;
        const bool changed=QDir::cleanPath(root->text())!=QDir::cleanPath(found) ||
            QDir::cleanPath(gradePath->text())!=QDir::cleanPath(g) ||
            QDir::cleanPath(dailyPath->text())!=QDir::cleanPath(roaming);
        if(changed){publishReady=false;autoDate=false;if(autoPublish)autoPublish->setChecked(false);}
        root->setText(found);gradePath->setText(g);dailyPath->setText(roaming);
        settings.setValue("officialData",roaming);
        return true;
    }
    void detectStudio(){
        if(!resolveStudioPaths(true)){
            warn("Automação local não localizada por completo. Verifique o acervo em AppData Local, o manifesto em AppData Roaming e a pasta GRADE. Nenhum caminho foi substituído.");
            return;
        }
        loadCatalog();
    }'''),
    ('''if(!result.error.isEmpty()){warn(result.error);return;}''','''if(!result.error.isEmpty()){state->setText("Acervo indisponível — "+result.error.section('\\n',0,0));state->setToolTip(result.error);warn(result.error);return;}'''),
    ('''        auto rootPath=root->text(),old=prefixSetting("audioSourcePrefix"),dest=prefixSetting("audioTargetPrefix");''','''        // First launch of the compatibility update: require a reviewed connection before auto publishing.
        if(!settings.value("integration/verified101",false).toBool()){
            autoPublish->setChecked(false);settings.setValue("integration/verified101",true);
        }
        resolveStudioPaths(false);
        auto rootPath=root->text(),old=prefixSetting("audioSourcePrefix"),dest=prefixSetting("audioTargetPrefix");'''),
    ('Catarina Maker | R02E.1 — GRADE por hora','Catarina Maker | 1.0.1 — GRADE por hora'),
])
# Use the exact TXT parser from Automation 1.0.17, provided with this patch.
import shutil
here=Path(__file__).resolve().parent
for name in ['legacy_txt_plan.cpp','legacy_txt_plan.hpp']:
    shutil.copyfile(here/name,p/'src/automacao'/name)
file=p/'src/main.cpp'
s=file.read_text(encoding='utf-8')
for old,new,count in [
    ('QSet<int> fixed;','QSet<int> fixed,flexible;',2),
    ('if(it.value().hardStart)fixed.insert(it.key());','if(it.value().hardStart)fixed.insert(it.key());if(it.value().flexibleStart)flexible.insert(it.key());',1),
    ('text+=(fixed.contains(it.key())?"!":"")+clockText(it.key());','text+=(flexible.contains(it.key())?"~":fixed.contains(it.key())?"!":"")+clockText(it.key());',1),
    ('text+=(m.hardStart?"!":"")+clockText(minute);','text+=(m.flexibleStart?"~":m.hardStart?"!":"")+clockText(minute);',1),
    ('if(m.hardStart)fixed.insert(minute);','if(m.hardStart)fixed.insert(minute);if(m.flexibleStart)flexible.insert(minute);',1),
    ('block.hardStart!=fixed.contains(block.minuteOfDay)','(block.hardStart!=fixed.contains(block.minuteOfDay)||block.flexibleStart!=flexible.contains(block.minuteOfDay))',2),
]:
    if s.count(old)!=count: raise RuntimeError('TXT anchor '+old)
    s=s.replace(old,new)
file.write_text(s,encoding='utf-8')

edit('src/main.cpp',[
    ('void reloadOfficial(){if(!realCatalog||!loadedDate.isValid())return;date->setDate(loadedDate);openDate(false,true);}', 'void reloadOfficial(){if(!realCatalog){warn("Conecte primeiro o Acervo oficial em Ajustes.");return;}if(loadedDate.isValid())date->setDate(loadedDate);openDate(false,true);}'),
    ('bool switchSource=!realCatalog||realGrade!=grade;', 'bool switchSource=!realCatalog||realGrade!=grade||QDir::cleanPath(settings.value("root").toString())!=QDir::cleanPath(root->text())||(!publishData.isEmpty()&&publishData!=QDir::cleanPath(dailyPath->text().trimmed()));'),
    ('const int cutoff=0;auto plan=publicationPlan', 'const int cutoff=automaticCutoff(loadedDate);auto plan=publicationPlan'),
    ('latestProt,today,0);','latestProt,today,automaticCutoff(loadedDate));'),
])
edit('CMakeLists.txt',[('project(CatarinaMaker VERSION 0.2.9 LANGUAGES CXX)','project(CatarinaMaker VERSION 1.0.1 LANGUAGES CXX)')])

# Adapt the imported Automation parser's last argument to Maker's established API:
# Maker: true = prefer dated TXT, false = weekly model only.
# Automation: true = weekly model only, false = prefer dated TXT.
# Keep every existing Maker call and regression test intact.
edit('src/automacao/legacy_txt_plan.hpp',[
    ('bool weeklyGradeOnly=false','bool preferDaily=true'),
])
edit('src/automacao/legacy_txt_plan.cpp',[
    ('bool weeklyGradeOnly) {','bool preferDaily) {'),
    ('weeklyGradeOnly&&source=="GRADE"','!preferDaily&&source=="GRADE"'),
])
