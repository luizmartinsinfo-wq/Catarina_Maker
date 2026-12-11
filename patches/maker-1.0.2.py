from pathlib import Path
import sys
p=Path(sys.argv[1])
def edit(file,old,new):
    path=p/file
    s=path.read_text(encoding='utf-8')
    if s.count(old)!=1: raise RuntimeError(f'{file}: expected one anchor: {old[:100]}')
    path.write_text(s.replace(old,new,1),encoding='utf-8')

file='src/automacao/audio_catalog.cpp'
edit(file,'    std::map<std::string,std::pair<std::string,std::string>> owners;\n','')
edit(file,'''            !ids.insert(r.id).second || !paths.insert(r.path).second ||
            (owners.count(r.code) && owners[r.code].second!=r.filename &&
             !(owners[r.code].first=="COMERCIAL" && r.category=="COMERCIAL"))) {
            error="Cadastro invalido na linha "+std::to_string(lineNo)+". Original preservado.";
            return false;
        }
        owners[r.code]={r.category,r.filename};''','''            false) {
            const std::string reason=!validCode(r.code,r.category)?"codigo invalido: "+r.code:
                std::find(categories().begin(),categories().end(),r.category)==categories().end()?"categoria desconhecida: "+r.category:
                "campos, formato ou assinatura invalidos";
            error="Cadastro invalido na linha "+std::to_string(lineNo)+" ("+reason+"). Original preservado.";
            return false;
        }
        if(!ids.insert(r.id).second || !paths.insert(r.path).second){
            error="Cadastro invalido na linha "+std::to_string(lineNo)+" (ID ou caminho duplicado). Original preservado.";
            return false;
        }
        // Same code may legitimately identify multiple audios, as in Automation 1.0.17.
        // Preserve every record here; do not rewrite the shared catalog.''')
edit(file,'''            std::find(categories().begin(),categories().end(),r.category)==categories().end() ||
            false) {''','''            std::find(categories().begin(),categories().end(),r.category)==categories().end()) {''')
edit('src/main.cpp','Catarina Maker | 1.0.1 — GRADE por hora','Catarina Maker | 1.0.2 — GRADE por hora')
edit('CMakeLists.txt','project(CatarinaMaker VERSION 1.0.1 LANGUAGES CXX)','project(CatarinaMaker VERSION 1.0.2 LANGUAGES CXX)')
test=r'''
#include "automacao/audio_catalog.hpp"
#include <chrono>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <string>
int main(){
    namespace fs=std::filesystem;
    auto dir=fs::temp_directory_path()/("maker_repeat_"+std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
    fs::create_directories(dir);auto file=dir/"acervo_pastas_v3.txt";
    const std::string header="CATARINA_ACERVO_PASTAS_V3\n";
    const std::string first="A \"ID1\" \"F1\" \"9DAD\" \"MUSICA\" \"Faixa A.mp3\" \"D:/Acervo/Faixa A.mp3\" \"S1:0123456789abcdef\" 1\n";
    const std::string second="A \"ID2\" \"F1\" \"9DAD\" \"MUSICA\" \"Faixa B.mp3\" \"D:/Acervo/Faixa B.mp3\" \"S1:0123456789abcdef\" 1\n";
    const std::string third="A \"ID3\" \"F2\" \"VIN01\" \"VINHETA\" \"Vinheta A.mp3\" \"D:/Vinhetas/Vinheta A.mp3\" \"S1:0123456789abcdef\" 1\n";
    const std::string fourth="A \"ID4\" \"F2\" \"VIN01\" \"VINHETA\" \"Vinheta B.mp3\" \"D:/Vinhetas/Vinheta B.mp3\" \"S1:0123456789abcdef\" 1\n";
    auto write=[&](const std::string& data){std::ofstream out(file,std::ios::binary|std::ios::trunc);out<<data;};
    auto read=[&](){std::ifstream in(file,std::ios::binary);return std::string(std::istreambuf_iterator<char>(in),{});};
    const auto original=header+first+second+third+fourth;
    write(original);
    catarina::catalog::Catalog c;std::string error;
    if(!c.load(file,error)||c.records().size()!=4||c.byCode("9DAD").size()!=2||c.byCode("VIN01").size()!=2||read()!=original){
        std::cerr<<"Valid repeated code rejected: "<<error<<"\n";fs::remove_all(dir);return 1;
    }
    write(original+first);
    if(c.load(file,error)||c.records().size()!=4||error.find("duplicado")==std::string::npos){
        std::cerr<<"Duplicate ID/path protection lost: "<<error<<"\n";fs::remove_all(dir);return 2;
    }
    write(original+"invalid row\n");
    if(c.load(file,error)||c.records().size()!=4){
        std::cerr<<"Malformed input accepted\n";fs::remove_all(dir);return 3;
    }
    fs::remove_all(dir);std::cout<<"Repeated codes accepted; distinct records retained; original unchanged; invalid records rejected.\n";
}
'''
(p/'tests/catalog_repeated_codes_test.cpp').write_text(test,encoding='utf-8')
with (p/'CMakeLists.txt').open('a',encoding='utf-8') as f:
    f.write('''
add_executable(catalog_repeated_codes_test tests/catalog_repeated_codes_test.cpp src/automacao/audio_catalog.cpp src/automacao/registered_folders.cpp src/automacao/legacy_txt_plan.cpp src/automacao/hora_certa.cpp)
target_include_directories(catalog_repeated_codes_test PRIVATE src)
add_test(NAME maker_catalog_repeated_codes COMMAND catalog_repeated_codes_test)
''')
