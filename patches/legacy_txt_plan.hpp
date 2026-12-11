#pragma once

#include <filesystem>
#include <string>
#include <vector>

namespace catarina::txt {

// Leitura de arquivos oficiais GRADE/MAPA. Nunca edita os TXT, nem o player.
// A expressao de codigos e preservada integralmente; resolve-la requer
// o cadastro e as regras de sorteio do acervo, que sao independentes.
struct PlannedBlock {
    std::string id;            // fonte|data|HH:MM, estavel entre releituras
    std::string date;          // yyyy-MM-dd
    int minuteOfDay = 0;
    std::string source;        // GRADE ou MAPA
    std::string codes;         // expressao original: VHT MUSIC, C000, +HC etc
    std::string program;
    std::string sourceFile;
    bool hardStart = false;
    bool flexibleStart = false;
};

struct ReadResult {
    std::vector<PlannedBlock> blocks;
    std::vector<std::string> errors;
};

// Local calendar dates (no timezone dependence). days=1..7 for tests/previews.
// A missing configured directory generates error but does not discard other source.
ReadResult readWindow(const std::filesystem::path& gradeFolder,
                      const std::filesystem::path& mapaFolder,
                      const std::string& startDate, int days = 2,bool weeklyGradeOnly=false);

} // namespace catarina::txt
