#include "legacy_txt_plan.hpp"

#include <algorithm>
#include <array>
#include <chrono>
#include <cctype>
#include <fstream>
#include <iomanip>
#include <regex>
#include <set>
#include <sstream>
#include <optional>
#include <iterator>
#include <stdexcept>
#include <string_view>
#include <utility>

namespace catarina::txt {
namespace {
using namespace std::chrono;
namespace fs = std::filesystem;

std::string asUtf8(const fs::path& p) {
    const auto u = p.filename().u8string();
    return {reinterpret_cast<const char*>(u.data()), u.size()};
}
std::string trim(const std::string& text) {
    const auto start = text.find_first_not_of(" \t\r\n");
    if (start == std::string::npos) return {};
    const auto end = text.find_last_not_of(" \t\r\n");
    return text.substr(start, end - start + 1);
}
void replaceAll(std::string& s, const std::string& from, const std::string& to) {
    std::size_t pos = 0;
    while ((pos = s.find(from, pos)) != std::string::npos) {
        s.replace(pos, from.size(), to);
        pos += to.size();
    }
}
std::string normalize(std::string s) {
    s = trim(s);
    // Remover diacriticos em UTF8 sem alterar a expressao de codigos.
    for (const auto& [a,b] : std::array<std::pair<const char*,const char*>,22>{
        {{"Á","A"},{"À","A"},{"Â","A"},{"Ã","A"},{"Ä","A"},
         {"É","E"},{"Ê","E"},{"È","E"},{"Í","I"},{"Ì","I"},
         {"Ó","O"},{"Ô","O"},{"Õ","O"},{"Ú","U"},{"Ü","U"},
         {"Ç","C"},{"á","A"},{"à","A"},{"â","A"},{"ã","A"},
         {"ç","C"},{"é","E"}}}) replaceAll(s,a,b);
    for (const auto& [a,b] : std::array<std::pair<const char*,const char*>,9>{
        {{"ê","E"},{"è","E"},{"í","I"},{"ó","O"},{"ô","O"},
          {"õ","O"},{"ú","U"},{"ü","U"},{"ì","I"}}}) replaceAll(s,a,b);
    for (char& c : s) if (static_cast<unsigned char>(c) < 128)
        c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
    if (s.size() > 6 && s.ends_with("-FEIRA")) s.resize(s.size()-6);
    return s;
}
std::string weekdayName(int weekday) {
    static const std::array<const char*,7> days = {
        "DOMINGO","SEGUNDA","TERCA","QUARTA","QUINTA","SEXTA","SABADO"};
    return days.at(static_cast<std::size_t>(weekday));
}
std::string dayIso(sys_days d) {
    const year_month_day ymd(d);
    std::ostringstream ss;
    ss << std::setfill('0') << std::setw(4) << int(ymd.year()) << '-'
       << std::setw(2) << unsigned(ymd.month()) << '-'
       << std::setw(2) << unsigned(ymd.day());
    return ss.str();
}
std::string legacyDate(sys_days d) {
    const year_month_day ymd(d);
    std::ostringstream ss;
    ss << std::setfill('0') << std::setw(2) << unsigned(ymd.day()) << '-'
       << std::setw(2) << unsigned(ymd.month()) << '-'
       << std::setw(4) << int(ymd.year());
    return ss.str();
}
std::string hhmm(int m) {
    std::ostringstream ss;
    ss << std::setfill('0') << std::setw(2) << m/60 << ':' << std::setw(2) << m%60;
    return ss.str();
}
std::optional<sys_days> parseIso(const std::string& s) {
    if (s.size() != 10 || s[4]!='-' || s[7]!='-') return {};
    for(std::size_t i=0;i<s.size();++i)
        if(i!=4 && i!=7 && !std::isdigit(static_cast<unsigned char>(s[i]))) return {};
    try {
        const int y=std::stoi(s.substr(0,4));
        const unsigned m=static_cast<unsigned>(std::stoul(s.substr(5,2)));
        const unsigned d=static_cast<unsigned>(std::stoul(s.substr(8,2)));
        const year_month_day ymd{year{y}, month{m}, day{d}};
        if (!ymd.ok()) return {};
        return sys_days{ymd};
    } catch(...) {return {};}
}
bool validUtf8(const std::string& text) {
    std::size_t i=0;
    while (i<text.size()) {
        const unsigned char a=static_cast<unsigned char>(text[i]);
        if (a<0x80) {++i;continue;}
        const int n=(a>=0xC2 && a<=0xDF)?2:
                    (a>=0xE0 && a<=0xEF)?3:(a>=0xF0 && a<=0xF4)?4:0;
        if (n==0 || i+static_cast<std::size_t>(n)>text.size()) return false;
        const auto b=static_cast<unsigned char>(text[i+1]);
        if ((b&0xC0)!=0x80 || (a==0xE0 && b<0xA0) ||
            (a==0xED && b>=0xA0) || (a==0xF0 && b<0x90) ||
            (a==0xF4 && b>=0x90)) return false;
        for(int j=2;j<n;++j)
            if((static_cast<unsigned char>(text[i+j])&0xC0)!=0x80) return false;
        i+=static_cast<std::size_t>(n);
    }
    return true;
}
std::string toUtf8Latin1(const std::string& bytes) {
    std::string out; out.reserve(bytes.size()*2);
    for(unsigned char x:bytes) {
        if(x<128) out.push_back(static_cast<char>(x));
        else {out.push_back(static_cast<char>(0xC0|(x>>6)));
              out.push_back(static_cast<char>(0x80|(x&0x3F)));}
    }
    return out;
}
std::string readText(const fs::path& p) {
    if (fs::file_size(p)>1024*1024) throw std::runtime_error("TXT maior que 1 MB: "+asUtf8(p));
    std::ifstream stream(p,std::ios::binary);
    if(!stream) throw std::runtime_error("impossivel abrir "+asUtf8(p));
    std::string s((std::istreambuf_iterator<char>(stream)),{});
    if(!validUtf8(s)) s=toUtf8Latin1(s);
    if(s.starts_with("\xEF\xBB\xBF")) s.erase(0,3);
    return s;
}
std::optional<fs::path> selectDayFile(const fs::path& root, sys_days date, const std::string& source,bool modelOnly=false) {
    std::vector<fs::path> files;
    for (const auto& entry : fs::directory_iterator(root)) {
        if (!entry.is_regular_file() || normalize(asUtf8(entry.path().extension())) != ".TXT") continue;
        files.push_back(entry.path());
    }
    std::sort(files.begin(),files.end(),[](const auto& a,const auto& b){return asUtf8(a)<asUtf8(b);});
    auto matching=[&](const std::string& name)->std::optional<fs::path>{
        for(const auto& p:files)
            if(normalize(asUtf8(p.stem()))==name) return p;
        return {};
    };
    if(!modelOnly){
        if (auto file=matching(legacyDate(date));file) return file;
        if (auto file=matching(source+legacyDate(date));file) return file;
        auto shortDate=legacyDate(date); shortDate.erase(6,2);
        if (auto file=matching(shortDate);file) return file;
        if (auto file=matching(source+shortDate);file) return file;
    }
    const int dow=weekday{date}.c_encoding();
    if (auto file=matching(weekdayName(dow));file) return file;
    static const std::array<const char*,7> shortDays={"DOM","SEG","TER","QUA","QUI","SEX","SAB"};
    if (auto file=matching(shortDays.at(static_cast<std::size_t>(dow)));file) return file;
    if (dow>=1 && dow<=5) if(auto file=matching("SEMANA");file) return file;
    return matching(source);
}
std::string bracketName(const std::string& name) {
    std::string encoded="[";
    for(char c:name){
        // O resolvedor usa ] como fechamento: nomes como "Faixa [Ao Vivo]"
        // precisam preservar o caractere sem encerrar o token no meio.
        if(c==']')encoded+='\\';
        encoded+=c;
    }
    return encoded+"]";
}
// Apenas no TXT da data: 00:00 Artista - Titulo, VHT, Outro artista - Musica
// Titulo com virgula: 00:00 "Artista - Amor, meu amor", VHT
// Converte cada nome em [nome] para o resolvedor existente; comandos e
// codigos antigos permanecem literais. Os MODELOS semanais nao mudam.
std::string dailyInlineExpression(const std::string& raw) {
    if(raw.empty())return {};
    std::vector<std::string> entries;
    std::string part;
    bool quoted=false;
    bool bracket=false;
    bool sawComma=false;
    for(std::size_t i=0;i<raw.size();++i){
        const char c=raw[i];
        if(c=='"'){
            if(quoted && i+1<raw.size() && raw[i+1]=='"') {part+='"';++i;}
            else quoted=!quoted;
        }else if(c=='[' && !quoted){bracket=true;part+=c;}
        else if(c==']' && !quoted){bracket=false;part+=c;}
        else if(c==',' && !quoted && !bracket){entries.push_back(trim(part));part.clear();sawComma=true;}
        else part+=c;
    }
    if(quoted)throw std::runtime_error("Aspas nao fechadas no TXT diario");
    entries.push_back(trim(part));
    // Campos vazios nao sao comandos e nao podem invalidar o dia inteiro.
    if(sawComma)std::erase_if(entries,[](const auto& e){return e.empty();});
    if(!sawComma){
        auto e=trim(raw);
        if(e.size()>=2 && e.front()=='"' && e.back()=='"')
            return bracketName(entries.front());
        // Manter sintaxe antiga: codigos separados por espacos, [nomes] e
        // comandos operacionais continuam validos nos TXT diarios antigos.
        if(e.empty() || e.front()=='[' || e.find_first_of(" \t")==std::string::npos)return e;
        // A sequencia classica `VHT MUSIC MUSIC` nao usa virgulas; reconhecer
        // seus codigos em maiusculas sem converter num falso titulo musical.
        bool oldCodes=true;
        std::istringstream words(e);
        std::string word;
        while(words>>word){
            if(word.size()>32 || !std::all_of(word.begin(),word.end(),[](unsigned char c){
                return std::isupper(c) || std::isdigit(c) || c=='_' || c=='-';
            }))oldCodes=false;
        }
        if(oldCodes && e.find(" - ")==std::string::npos)return e;
        // Uma unica faixa com nome completo, sem virgula.
        return bracketName(e);
    }
    std::string expression;
    for(const auto& entry:entries){
        std::string encoded=entry;
        const bool bracketed=entry.size()>=2 && entry.front()=='[' && entry.back()==']';
        // Um identificador unico pode ser codigo de pasta/arquivo ou comando;
        // se nao o for, o resolvedor tambem procura pelo nome exato no Acervo.
        const bool oneWord=std::all_of(entry.begin(),entry.end(),[](unsigned char ch){
            return std::isalnum(ch) || ch=='_' || ch=='-';
        });
        if(!bracketed && !oneWord)encoded=bracketName(entry);
        if(!expression.empty())expression+=' ';
        expression+=encoded;
    }
    return expression;
}

std::vector<PlannedBlock> parseOne(const fs::path& p,const std::string& source,sys_days day) {
    static const std::regex timeLine(R"(^([!~]?)(\d{1,2}):(\d{2})([!~]?)(?:[ \t,;|:\-]+(.*)|(\(.*))?$)");
    static const std::regex programLine(R"(^\s*PROGRAMA\s*:\s*(.+?)\s*$)",std::regex::icase);
    const std::string content=readText(p);
    // Apenas a GRADE especifica da data aceita um audio por linha. Os
    // modelos semanais e o MAPA seguem usando o contrato original.
    const auto stem=normalize(asUtf8(p.stem()));
    auto shortDate=legacyDate(day); shortDate.erase(6,2);
    const bool editableDay=(source=="GRADE"||source=="MAPA") &&
        (stem==legacyDate(day)||stem==source+legacyDate(day)||stem==shortDate||stem==source+shortDate);
    const int activeDay=weekday{day}.c_encoding();
    int sectionDay=activeDay;
    bool anyDay=false;
    std::string currentProgram;
    std::set<int> seenMinutes;
    std::vector<PlannedBlock> result;
    std::istringstream input(content);
    std::string original;
    int line=0;
    while(std::getline(input,original)) {
        ++line;
        std::string row=trim(original);
        std::string inlineProgram;
        // # e comentario somente fora de nomes entre aspas ou [nomes].
        // Ex.: "Artista - #1" e um titulo valido, nao um comentario.
        std::size_t hash=std::string::npos;
        bool inQuote=false; bool inBracket=false;
        // # dentro da identificacao inicial do bloco nao e comentario.
        std::smatch rawHeading;
        std::size_t labelEnd=0;
        if(std::regex_match(row,rawHeading,timeLine)){
            const int group=rawHeading[5].matched?5:6;
            if(rawHeading[group].matched){
                auto pos=static_cast<std::size_t>(rawHeading.position(group));
                if(pos<row.size() && row[pos]=='('){
                    int depth=0;
                    for(auto j=pos;j<row.size();++j){
                        if(row[j]=='(')++depth;
                        else if(row[j]==')' && --depth==0){labelEnd=j+1;break;}
                    }
                }
            }
        }
        for(std::size_t j=labelEnd;j<row.size();++j){
            const char ch=row[j];
            if(ch=='"'){
                if(inQuote && j+1<row.size() && row[j+1]=='"'){++j;continue;}
                inQuote=!inQuote;
            }else if(!inQuote && ch=='[')inBracket=true;
            else if(!inQuote && ch==']' && (j==0 || row[j-1]!='\\'))inBracket=false;
            else if(ch=='#' && !inQuote && !inBracket){hash=j;break;}
        }
        if(hash!=std::string::npos){
            std::smatch p;
            const std::string comment = row.substr(hash+1);
            if(std::regex_match(comment,p,programLine)) inlineProgram=trim(p[1].str());
            row=trim(row.substr(0,hash));
            if(row.empty() && !inlineProgram.empty()) currentProgram=inlineProgram;
        }
        if(row.empty()) continue;
        // Formato editavel GRADE/dd-mm-aaaa.txt:
        // 14:00 (linha de bloco)
        //     MUSIC (codigo de pasta) OU M000001 (codigo de audio)
        //     Amado Batista - Folha Seca (nome exato do audio, sem extensao)
        // O recuo identifica uma entrada, e nao outro horario/bloco.
        // Os mesmos arquivos ainda aceitam o formato classico '14:00 MUSIC'.
        if(editableDay && !result.empty() && !original.empty() &&
           std::isspace(static_cast<unsigned char>(original.front()))){
            std::smatch possibleTime;
            if(!std::regex_match(row,possibleTime,timeLine)){
                const bool codeOnly=!row.empty() &&
                    std::all_of(row.begin(),row.end(),[](unsigned char c){
                        return std::isalnum(c)||c=='_'||c=='-';
                    });
                if(codeOnly || (row.size()>=2 && row.front()=='[' && row.back()==']'))
                    result.back().codes += " " + row;
                else
                    result.back().codes += " " + bracketName(row);
                continue;
            }
        }
        std::string heading=row;
        if(heading.size()>=2 && heading.front()=='[' && heading.back()==']')
            heading=trim(heading.substr(1,heading.size()-2));
        const std::string section=normalize(heading);
        if(section=="TODOS") {anyDay=true;continue;}
        int matched=-1;
        for(int i=0;i<7;++i) if(section==weekdayName(i)) {matched=i;break;}
        if(matched>=0) {sectionDay=matched;anyDay=false;continue;}
        if(!anyDay && sectionDay!=activeDay) continue;
        std::smatch match;
        if(!std::regex_match(row,match,timeLine))
            throw std::runtime_error(asUtf8(p)+", linha "+std::to_string(line)+": horario ou codigos invalidos");
        const int h=std::stoi(match[2].str());
        const int m=std::stoi(match[3].str());
        if(h>23 || m>59)
            throw std::runtime_error(asUtf8(p)+", linha "+std::to_string(line)+": horario invalido");
        const int minute=h*60+m;
        if(!seenMinutes.insert(minute).second)
            throw std::runtime_error(asUtf8(p)+", linha "+std::to_string(line)+": horario repetido "+hhmm(minute));
        const auto date=dayIso(day);
        auto codes=trim(match[5].matched?match[5].str():match[6].str());
        // Nome manual do bloco: somente imediatamente depois do horario.
        // Parenteses nos titulos das faixas, depois dos codigos, continuam literais.
        std::string manualProgram;
        if(!codes.empty() && codes.front()=='('){
            std::size_t close=std::string::npos;
            int depth=0;
            for(std::size_t i=0;i<codes.size();++i){
                if(codes[i]=='(')++depth;
                else if(codes[i]==')' && --depth==0){close=i;break;}
            }
            if(close==std::string::npos)
                throw std::runtime_error(asUtf8(p)+", linha "+std::to_string(line)+": nome de bloco sem parenteses de fechamento");
            manualProgram=trim(codes.substr(1,close-1));
            codes=trim(codes.substr(close+1));
            // Separador opcional depois do nome, sem consumir comandos.
            if(!codes.empty() && (codes.front()==';' || codes.front()=='|' || codes.front()==','))
                codes=trim(codes.substr(1));
        }
        // Formato compacto de data (uma linha por horario, nomes separados
        // por virgula) sem prejudicar modelos semanais/linhas antigas.
        // Semicolon and pipe are legacy token separators; preserve them
        // unless CSV explicitly quotes them as part of a filename.
        const bool mapInline=source=="MAPA" &&
            (codes.find(',')!=std::string::npos||codes.find('"')!=std::string::npos);
        if((editableDay && source=="GRADE" || mapInline) && !codes.empty()) {
            try { codes=dailyInlineExpression(codes); }
            catch(const std::exception& e) {
                throw std::runtime_error(asUtf8(p)+", linha "+std::to_string(line)+", "+hhmm(minute)+": "+e.what());
            }
        }
        result.push_back({source+"|"+date+"|"+hhmm(minute),date,minute,source,
                          codes,!manualProgram.empty()?manualProgram:(inlineProgram.empty()?currentProgram:inlineProgram),
                          asUtf8(p),!match[1].str().empty() || !match[4].str().empty(),
                          match[1].str()!="!" && match[4].str()!="!" && (match[1].str()=="~" || match[4].str()=="~")});
    }
    return result;
}
} // namespace

ReadResult readWindow(const fs::path& gradeFolder, const fs::path& mapaFolder,
                      const std::string& startDate, int days,bool weeklyGradeOnly) {
    ReadResult result;
    const auto start=parseIso(startDate);
    if(!start || days<1 || days>7) {
        result.errors.push_back("DATA: janela invalida (yyyy-MM-dd, 1 a 7 dias)");
        return result;
    }
    for (const auto& [root,source] : std::array<std::pair<fs::path,std::string>,2>{
        {{gradeFolder,"GRADE"},{mapaFolder,"MAPA"}}}) {
        if(root.empty()) continue;
        std::error_code ec;
        if(!fs::is_directory(root,ec)) {
            result.errors.push_back(source+": pasta configurada indisponivel");
            continue;
        }
        for(int n=0;n<days;++n) {
            const auto date=*start+std::chrono::days{n};
            try {
                const auto path=selectDayFile(root,date,source,weeklyGradeOnly&&source=="GRADE");
                if(!path) continue;
                auto rows=parseOne(*path,source,date);
                result.blocks.insert(result.blocks.end(),
                    std::make_move_iterator(rows.begin()),std::make_move_iterator(rows.end()));
            } catch(const std::exception& ex) {
                result.errors.push_back(source+": "+dayIso(date)+": "+ex.what());
            }
        }
    }
    std::stable_sort(result.blocks.begin(), result.blocks.end(), [](const auto& a,const auto& b){
        if(a.date!=b.date) return a.date<b.date;
        if(a.minuteOfDay!=b.minuteOfDay) return a.minuteOfDay<b.minuteOfDay;
        return a.source=="MAPA" && b.source=="GRADE";
    });
    return result;
}
} // namespace catarina::txt
