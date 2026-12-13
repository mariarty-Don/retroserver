#include <iostream>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>
#include <filesystem>
#include <algorithm>
#include "httplib.h"

namespace fs = std::filesystem;

const std::string USERNAME = "admin";
const std::string PASSWORD = "1234";
const size_t MAX_FILE_SIZE = 50 * 1024 * 1024; // 50 MB

// === ГЛАВНАЯ ПЕРЕМЕННАЯ ===
// Меняй её на "all", "one" или "dos", чтобы управлять кнопками на главной странице
const std::string SERVER_PLATFORM_MODE = "one"; 

// Функция для чтения HTML-файлов
std::string read_file(const std::string& path) {
    std::ifstream file(path);
    if (!file.is_open()) return "<h1>404 Not Found</h1><p>Файл не найден: " + path + "</p>";
    std::stringstream buffer;
    buffer << file.rdbuf();
    return buffer.str();
}

// Функция для поиска файлов в папке
std::vector<std::string> list_files(const std::string& folder, const std::string& ext) {
    std::vector<std::string> files;
    if (!fs::exists(folder)) return files;
    for (const auto& entry : fs::directory_iterator(folder)) {
        if (entry.is_regular_file() && entry.path().extension() == ext) {
            files.push_back(entry.path().filename().string());
        }
    }
    std::sort(files.begin(), files.end());
    return files;
}

// Универсальная функция генерации карточек для списков игр
std::string generate_cards(const std::vector<std::string>& files, const std::string& ext, const std::string& icon, const std::string& player_route) {
    std::string cards = "";
    for (const auto& f : files) {
        std::string name = f.substr(0, f.find(ext));
        cards += "<div class=\"game-card\"><span class=\"game-icon\">" + icon + "</span><div class=\"game-name\">" + name + "</div>";
        cards += "<button class=\"play-btn\" onclick=\"window.location.href='/play_" + player_route + "?file=" + f + "'\">▶ Играть</button></div>";
    }
    return cards;
}

int main() {
    httplib::Server svr;

    // Раздача статики (Ресурсы и Игры)
    svr.set_mount_point("/resources/", "./resources");
    svr.set_mount_point("/games/", "./games");

    // === ГЛАВНАЯ СТРАНИЦА ===
auto serve_index = [](const httplib::Request&, httplib::Response& res) {
    std::string html = read_file("templates/index.html");
    
    // 1. Подмена PLATFORM_MODE (ваш существующий код)
    std::string target = "const PLATFORM_MODE = ";
    size_t pos = html.find(target);
    if (pos != std::string::npos) {
        size_t start_quote = html.find("\"", pos);
        size_t end_quote = html.find("\"", start_quote + 1);
        if (start_quote != std::string::npos && end_quote != std::string::npos) {
            html.replace(start_quote + 1, end_quote - start_quote - 1, SERVER_PLATFORM_MODE);
        }
    }

    // 2. НОВОЕ: Динамическая подмена ссылки для кнопки DOS+Windows
    std::string link_placeholder = "{dos_win_link}";
    size_t link_pos = html.find(link_placeholder);
    if (link_pos != std::string::npos) {
        // Если режим "one", кнопка ведет на all.html. 
        // Если режим другой, можно настроить другую логику (например, /dos.html)
        std::string target_link = (SERVER_PLATFORM_MODE == "one") ? "/all.html" : "/all.html"; 
        html.replace(link_pos, link_placeholder.length(), target_link);
    }

    res.set_content(html, "text/html; charset=utf-8");
};
svr.Get("/", serve_index);
svr.Get("/index.html", serve_index);

    // === СПИСКИ ИГР (Страницы) ===
    svr.Get("/nes.html", [](const httplib::Request&, httplib::Response& res) {
        auto files = list_files("games/nes", ".nes");
        std::string html = read_file("templates/nes.html");
        size_t pos = html.find("{cards_html}");
        if (pos != std::string::npos) html.replace(pos, 12, generate_cards(files, ".nes", "[NES]", "nes"));
        res.set_content(html, "text/html; charset=utf-8");
    });

    svr.Get("/dos.html", [](const httplib::Request&, httplib::Response& res) {
        auto files = list_files("games/dos", ".jsdos");
        std::string html = read_file("templates/dos.html");
        size_t pos = html.find("{cards_html}");
        if (pos != std::string::npos) html.replace(pos, 12, generate_cards(files, ".jsdos", "[DOS]", "dos"));
        res.set_content(html, "text/html; charset=utf-8");
    });

    svr.Get("/windows.html", [](const httplib::Request&, httplib::Response& res) {
        auto files = list_files("games/windows", ".jsdos"); // Если у винды другие расширения, поменяй тут
        std::string html = read_file("templates/windows.html");
        size_t pos = html.find("{cards_html}");
        if (pos != std::string::npos) html.replace(pos, 12, generate_cards(files, ".jsdos", "[WIN]", "dos")); // Винду запускаем через dos плеер
        res.set_content(html, "text/html; charset=utf-8");
    });

    svr.Get("/all.html", [](const httplib::Request&, httplib::Response& res) {
        // Объединенный список (DOS + Windows)
        auto dos_files = list_files("games/dos", ".jsdos");
        auto win_files = list_files("games/windows", ".jsdos"); 
        std::string html = read_file("templates/all.html");
        
        std::string all_cards = generate_cards(dos_files, ".jsdos", "[DOS]", "dos") + generate_cards(win_files, ".jsdos", "[WIN]", "dos");
        
        size_t pos = html.find("{cards_html}");
        if (pos != std::string::npos) html.replace(pos, 12, all_cards);
        res.set_content(html, "text/html; charset=utf-8");
    });

    svr.Get("/flash.html", [](const httplib::Request&, httplib::Response& res) {
        auto files = list_files("games/flash", ".swf");
        std::string html = read_file("templates/flash.html");
        size_t pos = html.find("{cards_html}");
        if (pos != std::string::npos) html.replace(pos, 12, generate_cards(files, ".swf", "[FLASH]", "flash"));
        res.set_content(html, "text/html; charset=utf-8");
    });

    // === ПЛЕЕРЫ ===
    svr.Get("/play_nes", [](const httplib::Request& req, httplib::Response& res) {
        if (!req.has_param("file") && !req.has_param("gameUrl")) { res.status = 400; return; }
        std::string game = req.has_param("file") ? req.get_param_value("file") : req.get_param_value("gameUrl");
        std::string html = read_file("templates/play_nes.html");
        size_t pos = html.find("{nes_name}");
        if (pos != std::string::npos) html.replace(pos, 10, game);
        res.set_content(html, "text/html; charset=utf-8");
    });

    svr.Get("/play_dos", [](const httplib::Request& req, httplib::Response& res) {
        if (!req.has_param("file")) { res.status = 400; return; }
        std::string file = req.get_param_value("file");
        std::string html = read_file("templates/play_dos.html");
        size_t pos = html.find("{dos_path}");
        if (pos != std::string::npos) html.replace(pos, 9, file);
        res.set_content(html, "text/html; charset=utf-8");
    });

    svr.Get("/play_flash", [](const httplib::Request& req, httplib::Response& res) {
        if (!req.has_param("file")) { res.status = 400; return; }
        std::string file = req.get_param_value("file");
        std::string html = read_file("templates/play_flash.html"); // Если нет такого шаблона, нужно создать
        size_t pos = html.find("{flash_path}");
        if (pos != std::string::npos) html.replace(pos, 12, file);
        res.set_content(html, "text/html; charset=utf-8");
    });

    // === ЗАГРУЗКА ФАЙЛОВ ===
    svr.Post("/upload_nes", [](const httplib::Request& req, httplib::Response& res) {
        if (req.form.has_file("file")) {
            const auto& file = req.form.get_file("file");
            std::string filename = file.filename;
            std::replace_if(filename.begin(), filename.end(), [](char c) { return !isalnum(c) && c != '.' && c != '-' && c != '_'; }, '_');
            std::ofstream ofs("games/nes/" + filename, std::ios::binary);
            ofs << file.content;
            ofs.close();
            res.set_redirect("/nes.html");
        } else { res.status = 400; res.set_content("No file uploaded", "text/plain"); }
    });

    svr.Post("/upload_dos", [](const httplib::Request& req, httplib::Response& res) {
        if (req.form.has_file("file")) {
            const auto& file = req.form.get_file("file");
            std::string filename = file.filename;
            std::replace_if(filename.begin(), filename.end(), [](char c) { return !isalnum(c) && c != '.' && c != '-' && c != '_'; }, '_');
            std::ofstream ofs("games/dos/" + filename, std::ios::binary);
            ofs << file.content;
            ofs.close();
            res.set_redirect("/dos.html");
        } else { res.status = 400; res.set_content("No file uploaded", "text/plain"); }
    });

    std::cout << "Server start on http://localhost:8080\n";
    std::cout << "Server mode: " << SERVER_PLATFORM_MODE << "\n";
    svr.listen("0.0.0.0", 8080);
    return 0;
}