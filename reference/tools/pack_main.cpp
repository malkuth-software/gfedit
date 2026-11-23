// pocket-reference-pack: codes the reference text into the pack the viewer
// reads. Usage: pocket-reference-pack <reference.txt> <reference.pack>
//
// The pack: "PRPK", then three little-endian 32-bit words (the format, the
// text's length and the code's length), the text's SHA-256, then the code
// (pack_coder/lz_coder.hpp).
#include "../pack_coder/lz_coder.hpp"
#include "../pack_coder/sha256.hpp"

#include <cstdint>
#include <cstdio>
#include <fstream>
#include <iostream>
#include <iterator>
#include <span>
#include <string>
#include <vector>

namespace {

void append_word(std::vector<std::uint8_t> &out, std::uint32_t value) {
    for (int shift = 0; shift < 32; shift += 8)
        out.push_back(static_cast<std::uint8_t>((value >> shift) & 0xFFU));
}

} // namespace

int main(int argc, char **argv) {
    if (argc != 3) {
        std::cerr << "usage: pocket-reference-pack <reference.txt> <reference.pack>\n";
        return 2;
    }
    std::ifstream input(argv[1], std::ios::binary);
    if (!input) {
        std::cerr << "pocket-reference-pack: cannot read " << argv[1] << '\n';
        return 1;
    }
    const std::vector<std::uint8_t> text{std::istreambuf_iterator<char>(input), std::istreambuf_iterator<char>()};
    std::vector<std::uint8_t> code;
    pl::lz_encode(std::span<const std::uint8_t>(text.data(), text.size()), code, 48);
    std::vector<std::uint8_t> check;
    if (!pl::lz_decode(std::span<const std::uint8_t>(code.data(), code.size()), text.size(), check) || check != text) {
        std::cerr << "pocket-reference-pack: the code does not decode to the text\n";
        return 1;
    }
    pl::Sha256 hash;
    hash.update(std::span<const std::uint8_t>(text.data(), text.size()));
    const pl::Sha256Digest digest = hash.finish();
    std::vector<std::uint8_t> pack{'P', 'R', 'P', 'K'};
    append_word(pack, 1U);
    append_word(pack, static_cast<std::uint32_t>(text.size()));
    append_word(pack, static_cast<std::uint32_t>(code.size()));
    pack.insert(pack.end(), digest.begin(), digest.end());
    pack.insert(pack.end(), code.begin(), code.end());
    std::ofstream output(argv[2], std::ios::binary | std::ios::trunc);
    output.write(reinterpret_cast<const char *>(pack.data()), static_cast<std::streamsize>(pack.size()));
    if (!output) {
        std::cerr << "pocket-reference-pack: cannot write " << argv[2] << '\n';
        return 1;
    }
    std::cout << argv[2] << ": " << text.size() << " bytes of text in " << pack.size() << '\n';
    return 0;
}
