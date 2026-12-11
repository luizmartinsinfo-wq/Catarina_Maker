from pathlib import Path
import sys
p=Path(sys.argv[1])
def edit(file,old,new):
    f=p/file
    s=f.read_text(encoding='utf-8')
    if s.count(old)!=1: raise RuntimeError(f'{file}: expected one anchor ({s.count(old)}): {old[:120]}')
    f.write_text(s.replace(old,new,1),encoding='utf-8')
def section(file,start,end,new):
    f=p/file;s=f.read_text(encoding='utf-8');a=s.index(start);b=s.index(end,a);f.write_text(s[:a]+new+s[b:],encoding='utf-8')
main='src/main.cpp'
# Exact model selection, no other file parsed.
edit('src/automacao/legacy_txt_plan.hpp','} // namespace catarina::txt','ReadResult readGradeFile(const std::filesystem::path& file,const std::string& date);\n} // namespace catarina::txt')
edit('src/automacao/legacy_txt_plan.cpp','} // namespace catarina::txt',r'''ReadResult readGradeFile(const fs::path& file,const std::string& date){
    ReadResult result;auto day=parseIso(date);
    if(!day){result.errors.push_back("Data invalida");return result;}
    try{result.blocks=parseOne(file,"GRADE",*day);}
    catch(const std::exception& e){result.errors.push_back(e.what());}
    return result;
}
} // namespace catarina::txt''')
# Indexed draw. Shared code pools and folder categories are distinct. Avoid repeatedly scanning 38k tracks for each candidate.
edit('src/core.hpp','inline size_t draw(',r'''inline bool sharedSource(const std::string& s){return s.starts_with("@RODIZIO:");}
inline bool matchesSource(const Track& t,const std::string& source){
    return sharedSource(source)?(!t.originalCode.empty()&&t.originalCode==source.substr(9)):t.category==source;
}
inline size_t draw(''')
section('src/core.hpp','    for(auto& s:entries) if(s.minute>=minMinute','inline std::vector<size_t> invalid',r'''    auto eligible=[&](const Slot& s){return s.minute>=minMinute&&s.category&&!s.locked&&(block<0||s.minute==block);};
    std::unordered_map<std::string,const Track*> byToken;
    std::unordered_map<std::string,std::vector<const Track*>> pools;
    for(const auto& t:catalog){
        byToken.emplace(t.token,&t);pools[t.category].push_back(&t);
        if(!t.originalCode.empty())pools["@RODIZIO:"+t.originalCode].push_back(&t);
    }
    std::vector<const Track*> resolved(entries.size(),nullptr);
    for(size_t i=0;i<entries.size();++i){
        auto& s=entries[i];
        if(eligible(s)){s.token.clear();s.officialTitle.clear();s.officialPath.clear();s.officialSeconds=0;}
        else if(auto it=byToken.find(s.token);it!=byToken.end())resolved[i]=it->second;
    }
    size_t missing=0;
    for(size_t i=0;i<entries.size();++i){
        auto& s=entries[i];if(!eligible(s))continue;
        auto it=pools.find(s.source);if(it==pools.end()||it->second.empty()){++missing;continue;}
        const auto& pool=it->second;
        auto allowedFast=[&](const Track* t){
            if(!t->music||(rules.songMinutes<=0&&rules.artistMinutes<=0))return true;
            for(size_t j=0;j<resolved.size();++j)
                if(j!=i&&resolved[j]&&conflict(*t,*resolved[j],std::abs(s.minute-entries[j].minute),rules))return false;
            return true;
        };
        const Track* choice=nullptr;
        std::uniform_int_distribution<size_t> pick(0,pool.size()-1);
        for(size_t n=0;n<std::min<size_t>(pool.size(),24)&&!choice;++n){
            auto t=pool[pick(rng)];if(allowedFast(t))choice=t;
        }
        if(!choice){
            size_t valid=0;
            for(auto t:pool)if(allowedFast(t)){
                ++valid;if(std::uniform_int_distribution<size_t>(1,valid)(rng)==1)choice=t;
            }
        }
        if(choice){s.token=choice->token;resolved[i]=choice;}else ++missing;
    }
    return missing;
}
''')
edit('src/core.hpp','(!t||t->category!=s.source)','(!t||!matchesSource(*t,s.source))')
# Ensure both day and block draw protect the past.
edit(main,'block?0:automaticCutoff(loadedDate)','automaticCutoff(loadedDate)')
# Read only the linked weekday file, not a combined weekly import.
section(main,'    bool readRealDay(','    void loadCatalog()',r'''    QString weeklyModel(QDate day) const{
        const QStringList shortNames{"SEG","TER","QUA","QUI","SEX","SAB","DOM"};
        const QStringList fullNames{"SEGUNDA","TERCA","QUARTA","QUINTA","SEXTA","SABADO","DOMINGO"};
        int i=day.dayOfWeek()-1;if(i<0||i>=7)return {};
        auto dir=QDir(realGrade);auto custom=settings.value("weeklyModel/"+QString::number(i+1)).toString();
        if(!custom.isEmpty()){
            if(QFileInfo(custom).fileName()!=custom||QFileInfo(custom).suffix().compare("txt",Qt::CaseInsensitive)!=0)return {};
            return dir.filePath(custom);
        }
        for(auto name:{shortNames[i]+".txt",fullNames[i]+".txt"})
            if(QFileInfo(dir.filePath(name)).isFile())return dir.filePath(name);
        return dir.filePath(shortNames[i]+".txt");
    }
    QString dailyGradeFile(QDate day) const{
        const auto dir=QDir(realGrade);
        for(auto stem:{day.toString("dd-MM-yyyy"),"GRADE"+day.toString("dd-MM-yyyy"),day.toString("dd-MM-yy"),"GRADE"+day.toString("dd-MM-yy")}){
            auto path=dir.filePath(stem+".txt");if(QFileInfo(path).isFile())return path;
        }
        return {};
    }
    void weeklySettings(){
        QDialog dialog(this);dialog.setWindowTitle("Vincular modelos semanais");auto layout=new QVBoxLayout(&dialog);
        layout->addWidget(new QLabel("Cada data usa somente o TXT vinculado ao seu dia. Pasta: "+realGrade));
        auto form=new QFormLayout;layout->addLayout(form);
        const QStringList names{"Segunda","Terça","Quarta","Quinta","Sexta","Sábado","Domingo"};
        std::vector<QLineEdit*> fields;auto monday=QDate(2026,12,7);
        for(int i=0;i<7;++i){
            auto row=new QHBoxLayout;auto field=new QLineEdit(QFileInfo(weeklyModel(monday.addDays(i))).fileName());
            fields.push_back(field);row->addWidget(field,1);
            button(row,"Procurar",[this,field]{auto path=QFileDialog::getOpenFileName(this,"Modelo do dia",realGrade,"TXT (*.txt)");
                if(path.isEmpty())return;
                if(QFileInfo(path).absolutePath().compare(QDir(realGrade).absolutePath(),Qt::CaseInsensitive)!=0){warn("Escolha um TXT da pasta GRADES oficial.");return;}
                field->setText(QFileInfo(path).fileName());});
            form->addRow(names[i],row);
        }
        auto actions=new QHBoxLayout;layout->addLayout(actions);actions->addStretch();
        button(actions,"Salvar vínculos",[&,this]{
            for(auto f:fields){auto v=f->text().trimmed();if(QFileInfo(v).fileName()!=v||QFileInfo(v).suffix().compare("txt",Qt::CaseInsensitive)!=0||!QFileInfo(QDir(realGrade).filePath(v)).isFile()){warn("Modelo não localizado na pasta GRADES: "+v);return;}}
            for(int i=0;i<7;++i)settings.setValue("weeklyModel/"+QString::number(i+1),fields[i]->text().trimmed());
            dialog.accept();
        });button(actions,"Cancelar",[&]{dialog.reject();});dialog.exec();
    }
    using GradeRead=catarina::txt::ReadResult;
    GradeRead exactGrade(QDate day,bool weekly) const {
        auto file=weekly?weeklyModel(day):dailyGradeFile(day);
        if(file.isEmpty()||!QFileInfo(file).isFile()){
            GradeRead r;r.errors.push_back(u("TXT não encontrado: "+file));return r;
        }
        return catarina::txt::readGradeFile(nativePath(file),u(day.toString(Qt::ISODate)));
    }
    void gradeSlots(const GradeRead& read,std::vector<Slot>& next,std::set<int>& times,QMap<int,QString>& names,bool weekly){
        QSet<QString> cats;QHash<QString,int> counts;QHash<QString,const Track*> direct;
        for(const auto& t:catalog){cats.insert(q(t.category));direct.insert(q(t.token).toUpper(),&t);if(!t.originalCode.empty())++counts[q(t.originalCode).toUpper()];}
        for(const auto& b:read.blocks){
            times.insert(b.minuteOfDay);names.insert(b.minuteOfDay,q(b.program));
            for(auto& token:gradeTokens(b.codes)){
                auto raw=q(token);auto code=raw.toUpper();if(code=="PAUSA"){raw="@PAUSA";code=raw;}
                const bool repeated=counts.value(code)>1;
                if(repeated&&weekly){next.push_back({b.minuteOfDay,u("@RODIZIO:"+code),{},true,false});continue;}
                auto t=direct.value(code,nullptr);
                const bool cat=!t&&!repeated&&cats.contains(code);
                if(!t&&!cat&&!repeated&&raw.startsWith('['))t=resolveTrack(raw);
                auto stored=cat?u(code):t?t->token:u(raw);
                Slot v{b.minuteOfDay,stored,cat?std::string():stored,cat,!cat};
                if(repeated){v.officialTitle=u("RODÍZIO — "+raw+" ("+QString::number(counts.value(code))+" áudios)");}
                next.push_back(std::move(v));
            }
        }
    }
    bool readRealDay(QDate day,std::vector<Slot>& next,std::set<int>& times,int mode=0){
        const bool weekly=mode==3||(mode==0&&dailyGradeFile(day).isEmpty());
        auto read=exactGrade(day,weekly);
        if(!read.errors.empty()||read.blocks.empty()){warn("GRADE: "+realGrade+"\nData: "+day.toString("dd/MM/yyyy")+"\n"+(read.errors.empty()?QString("Modelo sem blocos."):q(read.errors.front())));return false;}
        QMap<int,QString> names;gradeSlots(read,next,times,names,weekly);
        origin=weekly?"MODELO SEMANAL":"TXT DIÁRIO";originFile=q(read.blocks.front().sourceFile);sourceNames=names;
        if(weekly&&settings.value("weekly/autoDraw",true).toBool())draw(next,catalog,rules(),rng,-1,automaticCutoff(day));
        return true;
    }
''')
# A generated project is persisted automatically; never replace existing drafts by batch.
edit(main,'initPublication(false,result==1);dirty=false;', 'initPublication(false,result==1);dirty=result==0&&origin=="MODELO SEMANAL"&&settings.value("weekly/autoDraw",true).toBool();')
# New future TXT export uses the exact chosen model and a fresh official catalog.
# Preserve rigid and flexible flags, names, validate by the official reader. Shared codes become a unique [filename].
# Future-only new-file creation, no overwrite, verify current live state before final rename.
edit(main,'    void exportCompatible(){',r'''    bool futureTxt(QDate day,const std::vector<Slot>& entries,const std::set<int>& times,const QMap<int,QString>& names,const QString& model,QString& error){
        if(day<=QDate::currentDate()){error="Hoje/passado: utilize a publicação protegida a partir da GRADE oficial.";return false;}
        if(!dailyGradeFile(day).isEmpty()){error="TXT diário já existente, preservado.";return false;}
        auto read=catarina::txt::readGradeFile(nativePath(model),u(day.toString(Qt::ISODate)));
        if(!read.errors.empty()||read.blocks.empty()){error="Modelo de origem indisponível.";return false;}
        QMap<int,catarina::txt::PlannedBlock> meta;for(auto& b:read.blocks)meta.insert(b.minuteOfDay,b);
        catarina::catalog::Catalog fresh;std::string why;
        if(!fresh.load(nativePath(QDir(root->text()).filePath("acervo_pastas_v3.txt")),why)){error=q(why);return false;}
        QHash<QString,int> filenameCounts;QHash<QString,int> stemCounts;
        for(const auto& r:fresh.records()){
            auto f=QFileInfo(q(r.filename));++filenameCounts[f.fileName().toCaseFolded()];++stemCounts[f.completeBaseName().toCaseFolded()];
        }
        QHash<QString,const Track*> tracks;for(const auto& t:catalog)tracks.insert(q(t.token),&t);
        QString text;QMap<int,QStringList> expected;QStringList problems;
        for(int minute:times){
            auto b=meta.value(minute);auto name=names.value(minute,q(b.program));
            if(name.contains('\r')||name.contains('\n')){error="Nome de programa inválido.";return false;}
            text+=(b.hardStart?(b.flexibleStart?"~":"!"):"")+clockText(minute);
            if(!name.isEmpty())text+=" # PROGRAMA: "+name;text+="\n";expected[minute];
            auto [a,z]=blockRange(entries,minute);
            for(int i=a;i<z;++i){
                const auto& s=entries[i];QString code=publicationCode(q(s.token));
                auto t=tracks.value(q(s.token),nullptr);
                bool good=false;
                if(code=="PAUSA"||code=="HORA_CERTA")good=true;
                else if(t&&t->category=="TTS"&&code.startsWith("TTS_"))good=true;
                else if(t&&isAudio(t)&&QFileInfo(q(t->path)).isFile()&&QFileInfo(q(t->path)).isReadable()){
                    auto realCode=t->originalCode.empty()?t->token:t->originalCode;
                    auto records=fresh.byCode(realCode);const catarina::catalog::Record* match=nullptr;
                    for(auto r:records)if(r->category!="COMERCIAL"&&QDir::cleanPath(mappedAudioPath(q(r->path))).compare(QDir::cleanPath(q(t->path)),Qt::CaseInsensitive)==0){match=r;break;}
                    if(match&&records.size()==1){code=q(realCode);good=true;}
                    else if(match){
                        auto f=QFileInfo(q(match->filename));auto name=f.fileName();
                        if(filenameCounts.value(name.toCaseFolded())==1&&stemCounts.value(f.completeBaseName().toCaseFolded())==1){
                            name.replace("]","\\]");code="["+name+"]";good=true;
                        }
                    }
                }
                else if(code.startsWith("[TXT:")&&code.endsWith("]")){auto f=QFileInfo(mappedAudioPath(code.mid(5,code.size()-6)));good=f.isFile()&&f.isReadable();}
                if(!good||!localTxtToken(u(code))){if(problems.size()<20)problems<<clockText(minute)+" — "+q(s.token.empty()?s.source:s.token);continue;}
                expected[minute]<<code;text+="    "+code+"\n";
            }
        }
        if(!problems.isEmpty()){error="Referências sem resolução segura (até 20):\n"+problems.join("\n");return false;}
        for(auto it=meta.cbegin();it!=meta.cend();++it)if(it.value().hardStart&&!times.count(it.key())){error="Bloco fixo removido: "+clockText(it.key());return false;}
        QTemporaryDir temp;if(!temp.isValid()){error="Área temporária indisponível.";return false;}
        auto filename=day.toString("dd-MM-yyyy")+".txt";
        if(!writeText(temp.filePath(filename),text)){error="Falha na validação TXT.";return false;}
        auto check=catarina::txt::readGradeFile(nativePath(temp.filePath(filename)),u(day.toString(Qt::ISODate)));
        if(!check.errors.empty()||int(check.blocks.size())!=expected.size()){error="Leitor oficial rejeitou TXT.";return false;}
        for(auto& b:check.blocks){auto m=meta.value(b.minuteOfDay);
            if(!expected.contains(b.minuteOfDay)||gradeTokens(b.codes)!=gradeTokens(u(expected.value(b.minuteOfDay).join(' ')))||q(b.program)!=names.value(b.minuteOfDay,q(m.program))||b.hardStart!=m.hardStart||b.flexibleStart!=m.flexibleStart){error="Divergência na validação: "+clockText(b.minuteOfDay);return false;}
        }
        QLockFile lock(QDir(realGrade).filePath(".catarina-maker-publicacao.lock"));
        if(!lock.tryLock(0)){error="Outra publicação em andamento.";return false;}
        DailyRepository::State live;QString whyLive;
        if(DailyRepository::load(dailyPath->text().trimmed(),live,whyLive)!=DailyRepository::Status::Loaded){error="Não foi possível confirmar o estado operacional: "+whyLive;return false;}
        if(gradeProjection(live.timeline,u(day.toString(Qt::ISODate))).dateExists||day<=QDate::currentDate()||!dailyGradeFile(day).isEmpty()){
            error="Data já existente na Automação ou TXT diário; preservada.";return false;
        }
        const auto target=QDir(realGrade).filePath(filename);
        // Stage on same volume; QFile::rename refuses an existing target.
        const auto stage=target+".maker-"+QUuid::createUuid().toString(QUuid::Id128)+".tmp";
        if(!writeText(stage,text)){error="Falha ao preparar TXT.";return false;}
        if(!dailyGradeFile(day).isEmpty()||day<=QDate::currentDate()||!QFile::rename(stage,target)){QFile::remove(stage);error="Data existente ou gravação recusada.";return false;}
        return true;
    }
    QString generatedDraft(QDate day,const std::vector<Slot>& entries,const std::set<int>& times,const QMap<int,QString>& names,const QString& model) const{
        QString text="# Catarina Maker R01 - projeto local\n# ORIGEM "+QString::fromLatin1(QByteArray("MODELO SEMANAL").toBase64())+"\n# ARQUIVO "+QString::fromLatin1(model.toUtf8().toBase64())+"\n# FONTE_ALTERNATIVA 1\n";
        for(auto it=names.cbegin();it!=names.cend();++it)text+="# NOME "+clockText(it.key())+" "+QString::fromLatin1(it.value().toUtf8().toBase64())+"\n";
        for(int m:times)text+="# BLOCO "+clockText(m)+"\n";
        for(const auto& s:entries)text+=clockText(s.minute)+"\t"+(s.category?"C":"F")+"\t"+q(s.source)+"\t"+q(s.token)+"\t"+(s.locked?"1":"0")+"\t"+QString::fromLatin1(QByteArray::fromStdString(s.officialTitle).toBase64())+"\t"+QString::fromLatin1(QByteArray::fromStdString(s.officialPath).toBase64())+"\t"+QString::number(s.officialSeconds)+"\n";
        return text;
    }
    void generateDays(){
        if(!realCatalog||!QFileInfo(realGrade).isDir()){warn("Conecte primeiro a pasta GRADES e o acervo.");return;}
        if(dirty&&!save(false))return;
        QDialog dialog(this);dialog.setWindowTitle("Gerar programação por período");auto layout=new QVBoxLayout(&dialog);auto form=new QFormLayout;layout->addLayout(form);
        auto start=new QDateEdit(qMax(QDate::currentDate().addDays(1),date->date()));start->setMinimumDate(QDate::currentDate());start->setCalendarPopup(true);start->setDisplayFormat("dd/MM/yyyy");
        auto count=new QSpinBox;count->setRange(1,90);count->setValue(7);
        auto presets=new QHBoxLayout;for(int n:{1,7,14,30})button(presets,QString::number(n)+" dias",[count,n]{count->setValue(n);});
        form->addRow("Data inicial",start);form->addRow("Quantidade de dias",count);form->addRow("Atalhos",presets);
        auto send=new QCheckBox("Exportar novas datas diretamente à pasta GRADES");send->setChecked(false);layout->addWidget(send);
        auto note=new QLabel("Dias já existentes (projeto, TXT ou JSON) são preservados. Hoje: apenas sorteio futuro em projeto local; nunca sobrescreve a rádio. As regras atuais de sorteio são aplicadas.");note->setWordWrap(true);layout->addWidget(note);
        auto actions=new QHBoxLayout;layout->addLayout(actions);actions->addStretch();button(actions,"Gerar",[&]{dialog.accept();});button(actions,"Cancelar",[&]{dialog.reject();});
        if(dialog.exec()!=QDialog::Accepted)return;
        DailyRepository::State live;QString why;
        if(DailyRepository::load(dailyPath->text().trimmed(),live,why)!=DailyRepository::Status::Loaded){warn("Não foi possível conferir datas existentes: "+why);return;}
        if(!QDir().mkpath(draftDir())){warn("Pasta de projetos indisponível.");return;}
        int made=0,exported=0,skipped=0;QStringList report;
        QApplication::setOverrideCursor(Qt::WaitCursor);
        for(int n=0;n<count->value();++n){
            auto d=start->date().addDays(n);auto label=d.toString("dd/MM/yyyy");auto draft=draftDir()+"/"+d.toString("dd-MM-yyyy")+".tsv";
            if(d<QDate::currentDate()||QFileInfo::exists(draft)||!dailyGradeFile(d).isEmpty()||gradeProjection(live.timeline,u(d.toString(Qt::ISODate))).dateExists||d==loadedDate){++skipped;report<<label+" — existente, preservado";continue;}
            auto read=exactGrade(d,true);
            if(!read.errors.empty()||read.blocks.empty()){report<<label+" — modelo indisponível: "+weeklyModel(d);continue;}
            std::vector<Slot> entries;std::set<int> times;QMap<int,QString> names;gradeSlots(read,entries,times,names,true);
            auto missing=draw(entries,catalog,rules(),rng,-1,automaticCutoff(d));auto model=q(read.blocks.front().sourceFile);
            if(QFileInfo::exists(draft)||!writeText(draft,generatedDraft(d,entries,times,names,model))){report<<label+" — falha ao salvar projeto";continue;}
            ++made;QString message=label+" — projeto gerado";if(missing)message+="; "+QString::number(missing)+" posições sem candidato";
            if(send->isChecked()){QString error;if(futureTxt(d,entries,times,names,model,error)){++exported;message+="; TXT publicado";}else message+="; TXT não enviado: "+error;}
            report<<message;
        }
        QApplication::restoreOverrideCursor();
        QMessageBox msg(QMessageBox::Information,"Geração de programação",QString("%1 projetos gerados • %2 TXT enviados • %3 datas preservadas").arg(made).arg(exported).arg(skipped),QMessageBox::Ok,this);
        msg.setDetailedText(report.join("\n"));msg.exec();
    }
    void exportCompatible(){''')
# Use same validated future export on explicit publication of a newly generated draft.
edit(main,'if(alternateSource){publicationMessage("Não publicado: origem TXT/modelo em conferência local. Recarregue a GRADE oficial e concilie as alterações antes de publicar.");return;}',r'''if(alternateSource){
            if(!manual){publicationMessage("Projeto local salvo. Confirme a publicação manual da nova data.");return;}
            if(loadedDate<=QDate::currentDate()||!origin.contains("MODELO SEMANAL")){publicationMessage("Recarregue a GRADE oficial para publicar alterações em datas existentes/hoje.");return;}
            QString error;if(futureTxt(loadedDate,slots_,blockMinutes,blockNames,originFile,error)){publicationMessage("TXT publicado: "+loadedDate.toString("dd-MM-yyyy")+".txt — aguarda leitura pela Automação.");}
            else warn("TXT não publicado: "+error);return;
        }''')
edit(main,'button(integrationLayout,"Importar modelo semanal",[this]{if(loadedDate.isValid())date->setDate(loadedDate);openDate(true);});',r'''button(integrationLayout,"Vincular modelos por dia da semana",[this]{if(realCatalog)weeklySettings();else warn("Conecte primeiro a pasta GRADES.");});
    auto autoDrawModel=new QCheckBox("Sortear automaticamente ao carregar modelo");autoDrawModel->setChecked(settings.value("weekly/autoDraw",true).toBool());integrationLayout->addWidget(autoDrawModel);
    connect(autoDrawModel,&QCheckBox::toggled,this,[this](bool on){settings.setValue("weekly/autoDraw",on);});
    button(integrationLayout,"Importar modelo da data selecionada",[this]{openDate(true);});''')
edit(main,'button(actions,"Gerador Musical",[this]{generate(selected()?slots_[current()].minute:-1);});','button(actions,"Gerador Musical",[this]{generate(selected()?slots_[current()].minute:-1);});button(actions,"Gerar dias",[this]{generateDays();});')
# Keep individual and context-menu draws within the same cutoff and code pools.
edit(main,'if(act==roll){auto &v=slots_[i];std::vector<const Track*> pool;for(auto& t:catalog)if(t.category==v.source&&t.token!=v.token&&allowed(t,slots_,i,catalog,rules()))','if(act==roll){auto &v=slots_[i];if(v.minute<automaticCutoff(loadedDate)){warn("Horário passado: sorteio bloqueado.");return;}std::vector<const Track*> pool;for(auto& t:catalog)if(matchesSource(t,v.source)&&t.token!=v.token&&allowed(t,slots_,i,catalog,rules()))')
edit(main,'if(a==roll){draw(slots_,catalog,rules(),rng,minute);}','if(a==roll){if(minute<automaticCutoff(loadedDate)){warn("Horário passado: sorteio bloqueado.");return;}draw(slots_,catalog,rules(),rng,minute,automaticCutoff(loadedDate));}')
edit(main,'if(forceOfficial){QString old=draftDir()','if(forceOfficial||forceModel){QString old=draftDir()')
edit(main,'Modelo semanal (sem sorteio)','Modelo semanal vinculado')
edit(main,'Catarina Maker | 1.0.3 — GRADE por hora','Catarina Maker | 1.0.4 — GRADE por hora')
edit('CMakeLists.txt','project(CatarinaMaker VERSION 1.0.3 LANGUAGES CXX)','project(CatarinaMaker VERSION 1.0.4 LANGUAGES CXX)')
# Avoid depending on a particular Record type name (derive from the returned pointer).
edit(main,'const catarina::catalog::Record* match=nullptr;','decltype(records)::value_type match=nullptr;')
# Local export also accepts uniquely resolved shared selections as [filename], and preserves flexible start flags.
# Flexible-start serialization is already corrected by maker-1.0.1.py.
edit(main,'auto original=catarina::txt::readWindow(nativePath(realGrade),{},u(loadedDate.toString("yyyy-MM-dd")),1);','auto original=origin.contains("MODELO SEMANAL")&&!originFile.isEmpty()?catarina::txt::readGradeFile(nativePath(originFile),u(loadedDate.toString(Qt::ISODate))):catarina::txt::readWindow(nativePath(realGrade),{},u(loadedDate.toString("yyyy-MM-dd")),1);')
edit(main,'if(!localTxtToken(u(code))){warn("Formato não representável com segurança no TXT: "+code);return;}','''if(code.startsWith("MAKERID:")){auto t=lookup(catalog,u(code));if(t){auto name=QFileInfo(q(t->path)).fileName();name.replace("]","\\\\]");code="["+name+"]";}}
            if(!localTxtToken(u(code))){warn("Formato não representável com segurança no TXT: "+code);return;}''')
# Regression tests for selection and no-past/locked invariants.
test=r'''
#include "core.hpp"
#include "automacao/legacy_txt_plan.hpp"
#include <filesystem>
#include <fstream>
#include <chrono>
#include <iostream>
int main(){
    using namespace maker;
    std::vector<Track> c={{"A","V","a","a","a.mp3",false,"","","","VCM"},{"B","V","b","b","b.mp3",false,"","","","VCM"},{"C","V","c","c","c.mp3",false,"","","","OUTRO"}};
    std::vector<Slot> s={{5,"@RODIZIO:VCM","A",true,false},{50,"@RODIZIO:VCM","B",true,true},{60,"@RODIZIO:VCM","",true,false},{70,"V","",true,false}};
    std::mt19937 rng(1);
    if(draw(s,c,{0,0},rng,-1,30)||s[0].token!="A"||s[1].token!="B"||(s[2].token!="A"&&s[2].token!="B")||s[3].token.empty()||!invalid(s,c,{0,0}).empty())return 1;
    namespace fs=std::filesystem;
    auto dir=fs::temp_directory_path()/("maker_week_"+std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
    fs::create_directories(dir);{std::ofstream f(dir/"SAB.txt");f<<"~06:00 (SABADO) VCM\n";}{std::ofstream f(dir/"SEG.txt");f<<"00:00 OUTRO\n";}
    auto r=catarina::txt::readGradeFile(dir/"SAB.txt","2026-12-12");
    fs::remove_all(dir);
    if(!r.errors.empty()||r.blocks.size()!=1||r.blocks[0].minuteOfDay!=360||!r.blocks[0].hardStart||!r.blocks[0].flexibleStart||r.blocks[0].codes!="VCM")return 2;
    std::cout<<"Weekly model and shared-code generation checks passed\n";
}
'''
(p/'tests/weekly_generation_test.cpp').write_text(test,encoding='utf-8')
with (p/'CMakeLists.txt').open('a',encoding='utf-8') as f:
    f.write('''
add_executable(weekly_generation_test tests/weekly_generation_test.cpp src/automacao/legacy_txt_plan.cpp)
target_include_directories(weekly_generation_test PRIVATE src)
add_test(NAME maker_weekly_generation COMMAND weekly_generation_test)
''')
