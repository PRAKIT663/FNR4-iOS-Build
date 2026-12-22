  // Round 4: unpack the owner's DLC packages. Put the CON / LIVE / PIRS files (not the ZIPs) in
  // Documents/DLC; each one is unpacked once, into the content folder the game reads.
  void OnPostLoadXexImage() override {
#if REX_PLATFORM_IOS
    namespace fs = std::filesystem;
    const char* home = std::getenv("HOME");
    auto* state = runtime() ? runtime()->kernel_state() : nullptr;
    if (!home || !state || !state->content_manager()) return;
    const fs::path folder = fs::path(home) / "Documents" / "DLC";
    std::error_code ec;
    fs::create_directories(folder, ec);
    REXLOG_INFO("[R4-DLC] title {:08X}, looking in {}", state->title_id(), folder.string());
    if (state->title_id() != 0x45410894) return;
    std::vector<fs::path> files;
    for (const auto& e : fs::recursive_directory_iterator(folder, ec)) {
      if (e.is_regular_file(ec) && e.path().filename().string().front() != '.') files.push_back(e.path());
    }
    for (const auto& file : files) {
      char magic[4] = {};
      std::ifstream(file, std::ios::binary).read(magic, 4);
      const std::string kind(magic, 4);
      if (kind != "CON " && kind != "LIVE" && kind != "PIRS") {
        REXLOG_WARN("[R4-DLC] {}: not an Xbox 360 package (unzip it first?)", file.filename().string());
        continue;
      }
      const fs::path mark = file.parent_path() / (".installed-" + file.filename().string());
      if (fs::exists(mark, ec)) continue;
      const auto result = state->content_manager()->InstallContent(file);
      REXLOG_INFO("[R4-DLC] {}: result {:08X}", file.filename().string(), static_cast<uint32_t>(result));
      if (result == 0) std::ofstream(mark) << "ok\n";
    }
#endif
  }
