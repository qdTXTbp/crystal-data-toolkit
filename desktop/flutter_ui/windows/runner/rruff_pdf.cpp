// Offline page rasterization, without a shell association, PDF scripting,
// external links, or a local file URL in a web origin.
#include <flutter/method_result.h>
#include <flutter/encodable_value.h>
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Data.Pdf.h>
#include <winrt/Windows.Storage.h>
#include <winrt/Windows.Storage.Streams.h>
#include <algorithm>
#include <memory>

using PdfValue = flutter::EncodableValue;
using PdfReply = flutter::MethodResult<PdfValue>;

static winrt::fire_and_forget Render(std::wstring path, int index,
                                    std::shared_ptr<PdfReply> reply,
                                    std::weak_ptr<void> owner) {
  using namespace winrt::Windows;
  winrt::apartment_context ui;
  std::vector<uint8_t> png;
  uint32_t count=0;
  try {
    co_await winrt::resume_background();
    auto file=co_await Storage::StorageFile::GetFileFromPathAsync(path);
    auto doc=co_await Data::Pdf::PdfDocument::LoadFromFileAsync(file);
    count=doc.PageCount();
    if (index>=0 && static_cast<uint32_t>(index)<count) {
      auto page=doc.GetPage(static_cast<uint32_t>(index));
      Storage::Streams::InMemoryRandomAccessStream mem;
      Data::Pdf::PdfPageRenderOptions options;
      if (page.Size().Width>page.Size().Height) options.DestinationWidth(1700);
      else options.DestinationHeight(1900);
      co_await page.RenderToStreamAsync(mem, options);
      page.Close();
      if (mem.Size()>0 && mem.Size()<=16*1024*1024) {
        Storage::Streams::DataReader reader(mem.GetInputStreamAt(0));
        const auto size=static_cast<uint32_t>(mem.Size());
        auto n=co_await reader.LoadAsync(size);
        if (n==size) {
          png.resize(n);
          reader.ReadBytes(png);
        }
      }
    }
  } catch (...) { png.clear(); }
  try {
    co_await ui;
    if (!owner.expired()) {
      if (png.empty()) reply->Error("pdf","Cannot render PDF");
      else reply->Success(PdfValue(flutter::EncodableMap{
          {PdfValue("pages"),PdfValue(static_cast<int64_t>(count))},
          {PdfValue("png"),PdfValue(std::move(png))}}));
    }
  } catch (...) { /* Window closed. */ }
}

void RenderRruffPdf(std::wstring path, int page, std::unique_ptr<PdfReply> result,
                    std::weak_ptr<void> owner) {
  Render(std::move(path), page, std::shared_ptr<PdfReply>(std::move(result)), owner);
}
