#pragma once
#include <cstddef>
#include <cstdint>
#include <optional>
#include <exception>
#include <memory>
#include <stop_token>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace swiftedit {
enum class MarkdownKind { paragraph, heading, code, rule, table_row };
enum class MarkdownAlignment { left, center, right };
struct MarkdownColour {
    std::uint8_t red{}, green{}, blue{};
    bool operator==(const MarkdownColour &other) const {
        const bool equal = red == other.red && green == other.green && blue == other.blue;
        return equal;
    }
};
// The stx_rtf2md dialect's attribute spans ([text]{u color=#rrggbb size=+1})
// add underline, super/subscript, colours and a size step of -2 to +4
// relative to body text; plain Markdown leaves them unset.
// A link's destination, stored once per link: every span of the link's text shares it, so
// splitting the text into spans (one per line, one per run of equal style) never copies it.
class MarkdownUrl final {
public:
    MarkdownUrl() noexcept = default;
    explicit MarkdownUrl(std::shared_ptr<const std::string> text) noexcept : text_(std::move(text)) {}
    [[nodiscard]] std::string_view view() const noexcept {
        const std::string_view result = text_ ? std::string_view(*text_) : std::string_view{};
        return result;
    }
    operator std::string_view() const noexcept { return view(); }
    [[nodiscard]] bool empty() const noexcept { return view().empty(); }
    [[nodiscard]] std::size_t size() const noexcept { return view().size(); }
    bool operator==(std::string_view other) const noexcept { return view() == other; }
private:
    std::shared_ptr<const std::string> text_{};
};
struct MarkdownSpan {
    std::string text{};
    MarkdownUrl url{};
    bool bold{}, italic{}, code{}, strike{};
    bool underline{}, superscript{}, subscript{};
    std::optional<MarkdownColour> colour{}, background{};
    int size_step{};
    std::size_t column{};
};
struct MarkdownBlock {
    MarkdownKind kind{MarkdownKind::paragraph};
    std::vector<MarkdownSpan> spans{};
    std::size_t level{}, indent{}, columns{1};
    bool quoted{}, header{};
    // From the dialect's block attribute line ({align=center}).
    MarkdownAlignment alignment{MarkdownAlignment::left};
};
// Parses inert presentation only; links/images never access files or network.
// Raw HTML is treated as text. All source remains owned and unchanged by caller.
class MarkdownCancelled final : public std::exception {
public:
    const char *what() const noexcept override { return "Markdown parsing cancelled."; }
};
// Cancellation is observed around validation, at MD4C callbacks, during
// attribute decoding and before publication. Library work between callbacks,
// validation, allocation and cleanup are not hard-latency bounded.
[[nodiscard]] std::vector<MarkdownBlock> parse_markdown(std::string_view,
                                                     std::stop_token cancellation = {});
} // namespace swiftedit
