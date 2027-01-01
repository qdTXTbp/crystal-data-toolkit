// The RRUFF website, its verification and its downloads share one WebView2
// session. No browser cookie, host object, script message or filesystem API
// is exposed to the page. The desktop explicitly approves each download.
#include "rruff_browser.h"
#include "utils.h"

#include <flutter/method_channel.h>
#include <flutter/standard_method_codec.h>
#include <shlobj.h>
#include <wrl.h>
#include <WebView2.h>

#include <algorithm>
#include <cctype>
#include <cstdint>
#include <string>
#include <utility>
#include <vector>

namespace {
using Microsoft::WRL::Callback;
using Microsoft::WRL::ComPtr;
using Value = flutter::EncodableValue;
using Map = flutter::EncodableMap;
using Reply = flutter::MethodResult<Value>;
using Channel = flutter::MethodChannel<Value>;

std::string ReadString(LPWSTR raw) {
  const auto text = raw ? Utf8FromUtf16(raw) : "";
  CoTaskMemFree(raw);
  return text;
}
std::wstring Wide(const std::string& s) {
  if (s.empty() || s.find('\0') != std::string::npos) return {};
  const int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), -1, nullptr, 0);
  if (n < 2) return {};
  std::wstring dest(n, L'\0');
  MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), -1, dest.data(), n);
  dest.resize(n-1);
  return dest;
}
std::string Field(const Map& m, const char* key) {
  const auto it=m.find(Value(key));
  if (it!=m.end()) {
    if (auto p=std::get_if<std::string>(&it->second)) return *p;
  }
  return {};
}
int64_t Number(const Map& m, const char* key) {
  const auto it=m.find(Value(key));
  if (it!=m.end()) {
    if (auto p=std::get_if<int32_t>(&it->second)) return *p;
    if (auto p=std::get_if<int64_t>(&it->second)) return *p;
  }
  return 0;
}
bool Official(const std::string& url) {
  if (url.size()>8192 || url.rfind("https://",0)!=0 ||
      url.find_first_of(" \t\r\n\\")!=std::string::npos) return false;
  const auto end=url.find_first_of("/?#",8);
  auto host=url.substr(8,end-8);
  if (host.size()>4 && host.substr(host.size()-4)==":443") host.resize(host.size()-4);
  return host=="www.rruff.net" || host=="rruff.net" ||
         host=="rruff.info" || host=="www.rruff.info";
}
std::string WithoutQuery(std::string uri) {
  return uri.substr(0,uri.find_first_of("?#"));
}
// Only public version discriminators can leave the web session. Match
// workbench/rruff_site.py. Never forward opaque tickets or the full query.
std::string SelectionUri(const std::string& uri) {
  auto result=WithoutQuery(uri);
  auto start=uri.find('?');
  const auto end=uri.find('#');
  if (start==std::string::npos || start>end) return result;
  const auto query=uri.substr(start+1,end-start-1);
  static const std::string keys=
      "|id|file|file_id|record|record_id|version|kind|stage|type|processing|"
      "direction|wavelength|format|variant|";
  bool first=true;
  start=0;
  while (start<query.size()) {
    auto stop=query.find('&',start);
    auto pair=query.substr(start,stop-start);
    auto eq=pair.find('=');
    if (eq!=std::string::npos && eq>0 && pair.size()>eq+1 && pair.size()<=eq+97) {
      auto key=pair.substr(0,eq);
      std::transform(key.begin(),key.end(),key.begin(),[](unsigned char c){
        return static_cast<char>(std::tolower(c)); });
      auto value=pair.substr(eq+1);
      if (key.find_first_not_of("abcdefghijklmnopqrstuvwxyz_")==std::string::npos &&
          keys.find("|"+key+"|")!=std::string::npos &&
          value.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-")
              ==std::string::npos) {
        result+=(first?"?":"&")+key+"="+value;
        first=false;
      }
    }
    if (stop==std::string::npos) break;
    start=stop+1;
  }
  return result;
}
std::string Current(ICoreWebView2* view) {
  LPWSTR value=nullptr;
  if (FAILED(view->get_Source(&value))) return {};
  return ReadString(value);
}
// Only public adapter endpoints. The login page is never a data endpoint.
std::string ApiOrigin(const std::string& url) {
  if (url.size()>5000 || url.find_first_of("# \t\r\n\\")!=std::string::npos) return {};
  for (const auto prefix: {"https://www.crystallography.net/cod/",
        "https://optimade.materialsproject.org/", "https://oqmd.org/optimade/",
        "https://nomad-lab.eu/optimade/", "https://aflow.org/API/optimade/",
        "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/",
        "https://heas.labs.gt.ac.cn/api/v1/", "https://api.crossref.org/journals/",
        "https://refractiveindex.info/database/",
        "https://raw.githubusercontent.com/polyanskiy/refractiveindex.info-database/"}) {
    if (url.rfind(prefix,0)==0) return url.substr(0,url.find('/',8));
  }
  return {};
}
// Website-only sources may export a file from a signed-in page. Keep their
// host groups separate. No page scripts, token-bearing links or response
// interception are enabled in this mode.
std::string PortalHosts(const std::string& key) {
  if (key=="icsd") return " icsd.products.fiz-karlsruhe.de icsd.fiz-karlsruhe.de ";
  if (key=="icdd") return " www.icdd.com icdd.com ";
  if (key=="ccdc") return " www.ccdc.cam.ac.uk ccdc.cam.ac.uk ";
  if (key=="scifinder") return " www.cas.org scifinder.cas.org scifinder-n.cas.org accounts.cas.org ";
  if (key=="reaxys") return " www.reaxys.com reaxys.com www.elsevier.com id.elsevier.com ";
  if (key=="mindat") return " www.mindat.org mindat.org ";
  if (key=="cas") return " commonchemistry.cas.org ";
  if (key=="chemspider") return " www.chemspider.com chemspider.com ";
  if (key=="materials_project") return " materialsproject.org www.materialsproject.org optimade.materialsproject.org ";
  if (key=="gema") return " gem-a.com www.gem-a.com ";
  return {};
}
std::string PortalHost(const std::string& url,const std::string& group) {
  if (url.rfind("https://",0)!=0 || url.size()>8192 ||
      url.find_first_of(" \r\n\t\\")!=std::string::npos) return {};
  auto host=url.substr(8,url.find_first_of("/?#",8)-8);
  if (host.size()>4 && host.substr(host.size()-4)==":443") host.resize(host.size()-4);
  if (host.empty() || group.find(" "+host+" ")==std::string::npos) return {};
  return host;
}
}  // namespace

void RenderRruffPdf(std::wstring path, int page, std::unique_ptr<Reply> result,
                    std::weak_ptr<void> owner);

class RruffBrowser : public std::enable_shared_from_this<RruffBrowser> {
 public:
  RruffBrowser(flutter::BinaryMessenger* messenger, HWND parent, bool public_api)
      : parent_(parent), channel_(messenger, public_api?"crystal/reference-access":"crystal/rruff",
          &flutter::StandardMethodCodec::GetInstance()), public_api_(public_api) {}

  void Register() {
    channel_.SetMethodCallHandler([weak=weak_from_this()](const auto& call, auto result) {
      auto self=weak.lock();
      if (!self) { result->NotImplemented(); return; }
      const auto* m=call.arguments() ? std::get_if<Map>(call.arguments()) : nullptr;
      self->Handle(call.method_name(),m ? *m : Map{},std::move(result));
    });
  }

  ~RruffBrowser() {
    channel_.SetMethodCallHandler(nullptr);
    Close();
  }

 private:
  void Emit(const char* method,Map data={}) {
    if (session_.empty()) return;
    data[Value("view")]=Value(session_);
    channel_.InvokeMethod(method, std::make_unique<Value>(std::move(data)));
  }

  void Cancel() {
    if (offer_) {
      offer_->put_Cancel(TRUE);
      offer_.Reset();
    }
    if (defer_) {
      auto done=std::move(defer_);
      done->Complete();
    }
    if (download_) {
      auto active=std::move(download_);
      active->Cancel();
    }
    staged_.clear();
  }

  void Close() {
    ++generation_;
    session_.clear();
    pending_url_.clear();
    navigation_=0;
    status_=0;
    Cancel();
    view_.Reset();
    if (controller_) controller_->Close();
    controller_.Reset();
    origin_.clear();
    target_.clear();
    portal_hosts_.clear();
    delivered_=false;
  }

  bool Allowed(const std::string& url) const {
    if (!public_api_) return Official(url);
    if (!portal_hosts_.empty()) return !PortalHost(url,portal_hosts_).empty();
    return !origin_.empty() && url.rfind(origin_+"/",0)==0 && url.size()<=8192 &&
           url.find_first_of(" \r\n\t\\")==std::string::npos;
  }

  void ReadPublic(ICoreWebView2WebResourceRequest* request,
                  ICoreWebView2WebResourceResponseView* response) {
    if (!public_api_ || !portal_hosts_.empty() || pending_url_!=target_ || status_!=200 || delivered_) return;
    LPWSTR method=nullptr;
    if (FAILED(request->get_Method(&method)) || ReadString(method)!="GET") return;
    ComPtr<ICoreWebView2HttpResponseHeaders> headers;
    LPWSTR raw=nullptr;
    if (FAILED(response->get_Headers(&headers)) || !headers ||
        FAILED(headers->GetHeader(L"Content-Type",&raw))) return;
    auto type=ReadString(raw);
    std::transform(type.begin(),type.end(),type.begin(),
                   [](unsigned char c){return static_cast<char>(std::tolower(c));});
    type=type.substr(0,type.find(';'));
    if (type!="application/json" && type!="application/vnd.api+json" &&
        type!="text/plain" && type!="text/csv" && type!="application/yaml" &&
        type!="chemical/x-cif" && type!="application/x-yaml") return;
    response->GetContent(Callback<ICoreWebView2WebResourceResponseViewGetContentCompletedHandler>(
      [weak=weak_from_this(),generation=generation_,nav=navigation_](HRESULT hr,IStream* data)->HRESULT{
        auto self=weak.lock();
        if (!self || self->generation_!=generation || self->navigation_!=nav ||
            self->delivered_ || FAILED(hr) || !data) return S_OK;
        std::vector<uint8_t> bytes,chunk(65536);
        ULONG count=0;
        for (;;) {
          if (FAILED(data->Read(chunk.data(),static_cast<ULONG>(chunk.size()),&count))) return S_OK;
          if (!count) break;
          if (bytes.size()+count>8*1024*1024) {self->Emit("limit");return S_OK;}
          bytes.insert(bytes.end(),chunk.begin(),chunk.begin()+count);
        }
        if (!bytes.empty()) {
          const auto start=std::find_if_not(bytes.begin(),bytes.end(),[](uint8_t c){return std::isspace(c)!=0;});
          if (start==bytes.end() || *start=='<') return S_OK;
          self->delivered_=true;
          self->Emit("response",{{Value("navigation"),Value(static_cast<int64_t>(nav))},
                                 {Value("data"),Value(std::move(bytes))}});
        }
        return S_OK;
      }).Get());
  }

  void RuntimeError(const char* stage, HRESULT status) {
    Emit("runtime", {{Value("stage"),Value(stage)},
                     {Value("code"),Value(static_cast<int64_t>(static_cast<DWORD>(status)))}});
  }

  void Open(const Map& m) {
    Close();
    visible_=false;
    // Give responsive pages a usable viewport without flashing a browser
    // over the native results. Dart shows the control only after layout.
    bounds_={0,0,1100,720};
    session_=Field(m,"view");
    const auto url=Field(m,"url");
    const auto provider=Field(m,"provider");
    if (public_api_ && !provider.empty()) {
      portal_hosts_=PortalHosts(provider);
      if (portal_hosts_.empty()) { Emit("blocked"); return; }
    } else if (public_api_) {origin_=ApiOrigin(url); target_=url;}
    if (!Allowed(url)) { Emit("blocked"); return; }
    PWSTR base=nullptr;
    const HRESULT location=SHGetKnownFolderPath(FOLDERID_LocalAppData,KF_FLAG_CREATE,nullptr,&base);
    if (FAILED(location)) { RuntimeError("profile",location); return; }
    std::wstring profile=std::wstring(base)+L"\\CrystalDataToolkit\\";
    profile+=public_api_?L"Reference-Web\\"+Wide(portal_hosts_.empty()?origin_.substr(8):"portal-"+provider):L"RRUFF-Web";
    CoTaskMemFree(base);
    const auto init=Callback<ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler>(
        [weak=weak_from_this(),id=generation_,url](HRESULT status, ICoreWebView2Environment* env)->HRESULT{
      auto self=weak.lock();
      if (!self || self->generation_!=id) return S_OK;
      if (FAILED(status) || !env) { self->RuntimeError("environment",status); return S_OK; }
      const auto cb=Callback<ICoreWebView2CreateCoreWebView2ControllerCompletedHandler>(
          [weak,id,url](HRESULT hr, ICoreWebView2Controller* ctl)->HRESULT{
        auto browser=weak.lock();
        if (!browser || browser->generation_!=id) {
          if (ctl) ctl->Close();
          return S_OK;
        }
        if (FAILED(hr) || !ctl || !browser->Attach(ctl)) {
          if (ctl) ctl->put_IsVisible(FALSE);
          browser->RuntimeError(ctl ? "attach" : "controller",FAILED(hr)?hr:E_NOINTERFACE);
        } else {
          browser->Go(url);
        }
        return S_OK;
      });
      const HRESULT start=env->CreateCoreWebView2Controller(self->parent_,cb.Get());
      if (FAILED(start)) self->RuntimeError("controller",start);
      return S_OK;
    });
    const HRESULT created=CreateCoreWebView2EnvironmentWithOptions(nullptr,profile.c_str(),nullptr,init.Get());
    if (FAILED(created)) RuntimeError("loader",created);
  }

  void Go(const std::string& url) {
    if (!Allowed(url)) { Emit("blocked"); return; }
    if (!view_ || FAILED(view_->Navigate(Wide(url).c_str()))) Emit("network");
  }

  bool Attach(ICoreWebView2Controller* ctl) {
    controller_=ctl;
    ctl->put_IsVisible(FALSE);
    if (FAILED(ctl->get_CoreWebView2(&view_))) return false;
    ComPtr<ICoreWebView2_4> modern;
    if (FAILED(view_.As(&modern))) return false;
    ComPtr<ICoreWebView2Controller4> ctl4;
    if (SUCCEEDED(controller_.As(&ctl4))) ctl4->put_AllowExternalDrop(FALSE);
    ComPtr<ICoreWebView2Settings> settings;
    if (FAILED(view_->get_Settings(&settings))) return false;
    settings->put_AreDevToolsEnabled(FALSE);
    settings->put_AreHostObjectsAllowed(FALSE);
    settings->put_IsWebMessageEnabled(FALSE);
    settings->put_AreDefaultContextMenusEnabled(FALSE);
    settings->put_IsStatusBarEnabled(FALSE);
    ComPtr<ICoreWebView2Settings4> preferences;
    if (SUCCEEDED(settings.As(&preferences))) {
      preferences->put_IsPasswordAutosaveEnabled(FALSE);
      preferences->put_IsGeneralAutofillEnabled(FALSE);
    }
    EventRegistrationToken token{};
    const auto weak=weak_from_this();
    const auto id=generation_;
    auto active=[weak,id]() {
      auto s=weak.lock();
      return s && s->generation_==id ? s : std::shared_ptr<RruffBrowser>{};
    };
    if (FAILED(view_->add_NavigationStarting(
        Callback<ICoreWebView2NavigationStartingEventHandler>(
        [active](ICoreWebView2*, ICoreWebView2NavigationStartingEventArgs* args)->HRESULT{
          auto self=active();
          LPWSTR raw=nullptr;
          args->get_Uri(&raw);
          auto uri=ReadString(raw);
          if (!self || !self->Allowed(uri)) {
            args->put_Cancel(TRUE);
            if (self) self->Emit("blocked");
          } else {
            args->get_NavigationId(&self->navigation_);
            self->pending_url_=uri.substr(0,uri.find('#'));
            self->status_=0;
            self->retry_after_=0;
            Map loading={{Value("navigation"),Value(static_cast<int64_t>(self->navigation_))}};
            if (!self->portal_hosts_.empty())
              loading.emplace(Value("host"),Value(PortalHost(uri,self->portal_hosts_)));
            self->Emit("loading",std::move(loading));
          }
          return S_OK;
        }).Get(), &token))) return false;
    // Older SDKs do not expose HTTP status in NavigationCompleted. Inspect
    // only the pending document, never a challenge frame or subresource.
    if (FAILED(modern->add_WebResourceResponseReceived(
        Callback<ICoreWebView2WebResourceResponseReceivedEventHandler>(
        [active](ICoreWebView2*,ICoreWebView2WebResourceResponseReceivedEventArgs* args)->HRESULT{
          auto self=active();
          if (!self || self->pending_url_.empty()) return S_OK;
          ComPtr<ICoreWebView2WebResourceRequest> request;
          LPWSTR raw=nullptr;
          if (FAILED(args->get_Request(&request)) || !request ||
              FAILED(request->get_Uri(&raw))) return S_OK;
          if (ReadString(raw)!=self->pending_url_) return S_OK;
          ComPtr<ICoreWebView2WebResourceResponseView> response;
          if (FAILED(args->get_Response(&response)) || !response) return S_OK;
          response->get_StatusCode(&self->status_);
          self->ReadPublic(request.Get(),response.Get());
          if (self->status_==429 || self->status_==503) {
            ComPtr<ICoreWebView2HttpResponseHeaders> headers;
            LPWSTR wait=nullptr;
            if (SUCCEEDED(response->get_Headers(&headers)) && headers &&
                SUCCEEDED(headers->GetHeader(L"Retry-After",&wait))) {
              const auto value=ReadString(wait);
              if (!value.empty() && value.size()<=6 &&
                  value.find_first_not_of("0123456789")==std::string::npos) {
                self->retry_after_=std::stoi(value);
              }
            }
          }
          return S_OK;
        }).Get(),&token))) return false;
    // A database record can change inside a single WebView document.
    // Notify the desk without forwarding URLs, HTML or authentication data.
    modern->add_DOMContentLoaded(
        Callback<ICoreWebView2DOMContentLoadedEventHandler>(
        [active](ICoreWebView2*, ICoreWebView2DOMContentLoadedEventArgs* args)->HRESULT{
          auto self=active();
          UINT64 nav=0;
          if (self && SUCCEEDED(args->get_NavigationId(&nav)) && nav==self->navigation_)
            self->Emit("recordsChanged",{{Value("navigation"),Value(static_cast<int64_t>(nav))}});
          return S_OK;
        }).Get(),&token);
    view_->add_HistoryChanged(
        Callback<ICoreWebView2HistoryChangedEventHandler>(
        [active](ICoreWebView2*, IUnknown*)->HRESULT{
          if (auto self=active())
            self->Emit("recordsChanged",{{Value("navigation"),Value(static_cast<int64_t>(self->navigation_))}});
          return S_OK;
        }).Get(),&token);
    if (FAILED(view_->add_NewWindowRequested(
        Callback<ICoreWebView2NewWindowRequestedEventHandler>(
        [active](ICoreWebView2*,ICoreWebView2NewWindowRequestedEventArgs* args)->HRESULT{
          args->put_Handled(TRUE);
          auto self=active();
          LPWSTR raw=nullptr;
          args->get_Uri(&raw);
          auto uri=ReadString(raw);
          BOOL click=FALSE;
          args->get_IsUserInitiated(&click);
          if (self && click) self->Go(uri);
          return S_OK;
        }).Get(),&token))) return false;
    if (FAILED(view_->add_PermissionRequested(
        Callback<ICoreWebView2PermissionRequestedEventHandler>(
        [](ICoreWebView2*, ICoreWebView2PermissionRequestedEventArgs* args)->HRESULT{
          return args->put_State(COREWEBVIEW2_PERMISSION_STATE_DENY);
        }).Get(),&token))) return false;
    if (FAILED(view_->add_NavigationCompleted(
        Callback<ICoreWebView2NavigationCompletedEventHandler>(
        [active](ICoreWebView2* view, ICoreWebView2NavigationCompletedEventArgs* args)->HRESULT{
          auto self=active();
          if (!self) return S_OK;
          UINT64 nav=0;
          if (SUCCEEDED(args->get_NavigationId(&nav)) && nav!=self->navigation_) return S_OK;
          self->pending_url_.clear();
          BOOL ok=FALSE,back=FALSE;
          args->get_IsSuccess(&ok);
          view->get_CanGoBack(&back);
          COREWEBVIEW2_WEB_ERROR_STATUS error{};
          args->get_WebErrorStatus(&error);
          auto uri=Current(view);
          Map details={{Value("status"),Value(self->status_)},
                       {Value("navigation"),Value(static_cast<int64_t>(nav))},
                       {Value("back"),Value(bool(back))},
                       {Value("retryAfter"),Value(self->retry_after_)},
                       {Value("code"),Value(static_cast<int>(error))}};
          if ((ok || self->status_>=400) && self->Allowed(uri)) {
            if (self->public_api_) details.emplace(Value("atTarget"),Value(uri==self->target_));
            else details.emplace(Value("url"),Value(WithoutQuery(uri)));
            self->Emit("loaded",std::move(details));
          } else if (!ok && error!=COREWEBVIEW2_WEB_ERROR_STATUS_OPERATION_CANCELED &&
                     !self->download_) {
            self->Emit("network",std::move(details));
          }
          return S_OK;
        }).Get(),&token))) return false;
    if (FAILED(modern->add_DownloadStarting(
        Callback<ICoreWebView2DownloadStartingEventHandler>(
        [active](ICoreWebView2* sender, ICoreWebView2DownloadStartingEventArgs* args)->HRESULT{
          args->put_Handled(TRUE);
          auto self=active();
          if (!self || !self->Offer(sender,args)) args->put_Cancel(TRUE);
          return S_OK;
        }).Get(),&token))) return false;
    SetBounds();
    return true;
  }

  bool Offer(ICoreWebView2* sender, ICoreWebView2DownloadStartingEventArgs* args) {
    if (download_) { Emit("busy"); return false; }
    ComPtr<ICoreWebView2DownloadOperation> operation;
    if (FAILED(args->get_DownloadOperation(&operation))) return false;
    LPWSTR raw=nullptr;
    operation->get_Uri(&raw);
    std::string origin=ReadString(raw);
    // IMA table exports may be same-origin client-generated blobs.
    if (origin.rfind("blob:",0)==0 && Official(Current(sender)) && Official(origin.substr(5))) {
      origin=WithoutQuery(Current(sender));
    }
    const bool portal=!portal_hosts_.empty();
    if (portal && origin.rfind("blob:",0)==0 && Allowed(origin.substr(5))) origin=origin.substr(5);
    if (public_api_ ? (delivered_ || (portal ? !Allowed(origin) || !Allowed(Current(sender)) :
                                    origin!=target_)) : !Official(origin)) {
      Emit("blocked"); return false;
    }
    raw=nullptr;
    args->get_ResultFilePath(&raw);
    auto filename=ReadString(raw);
    filename=filename.substr(filename.find_last_of("/\\")+1);
    INT64 total=-1;
    operation->get_TotalBytesToReceive(&total);
    if (FAILED(args->GetDeferral(&defer_))) return false;
    download_=operation;
    offer_=args;
    ++serial_;
    if (public_api_) {
      delivered_=true;
      Map details={{Value("size"),Value(total)},{Value("serial"),Value(serial_)}};
      if (portal) {
        details.emplace(Value("filename"),Value(filename));
        details.emplace(Value("host"),Value(PortalHost(origin,portal_hosts_)));
      }
      Emit("offer",std::move(details));
      return true;
    }
    Emit("offer",{{Value("filename"),Value(filename)},{Value("size"),Value(total)},
                  {Value("origin"),Value(SelectionUri(origin))},{Value("serial"),Value(serial_)}});
    return true;
  }

  void Status(bool force=false) {
    if (!download_ || offer_) return;
    COREWEBVIEW2_DOWNLOAD_STATE state{};
    INT64 received=0, total=-1;
    download_->get_State(&state);
    download_->get_BytesReceived(&received);
    download_->get_TotalBytesToReceive(&total);
    Map note={{Value("serial"),Value(serial_)},{Value("received"),Value(received)},
              {Value("total"),Value(total)}};
    if (received>limit_ || total>limit_) {
      Cancel();
      Emit("limit",note);
      return;
    }
    if (state==COREWEBVIEW2_DOWNLOAD_STATE_COMPLETED) {
      LPWSTR target=nullptr;
      download_->get_ResultFilePath(&target);
      const bool same=target && _wcsicmp(target,staged_.c_str())==0;
      CoTaskMemFree(target);
      download_.Reset();
      staged_.clear();
      Emit(same && (total<0 || total==received) ? "complete" : "interrupted",note);
    } else if (state==COREWEBVIEW2_DOWNLOAD_STATE_INTERRUPTED) {
      BOOL resumable=FALSE;
      download_->get_CanResume(&resumable);
      if (!resumable) download_.Reset();
      note[Value("resumable")]=Value(bool(resumable));
      Emit("interrupted",note);
    } else if (force || GetTickCount64()-last_>130) {
      last_=GetTickCount64();
      Emit("progress",note);
    }
  }

  bool Accept(const Map& args) {
    if (!offer_ || !download_ || !defer_ || serial_!=Number(args,"serial")) return false;
    const auto path=Wide(Field(args,"stage"));
    const auto handle=Wide(Field(args,"handle"));
    const auto slash=path.find_last_of(L'\\');
    limit_=Number(args,"maximum");
    // The server creates a private empty directory and an unpredictable leaf.
    if (slash==std::wstring::npos || handle.size()!=32 ||
        handle.find_first_not_of(L"0123456789abcdef")!=std::wstring::npos ||
        path.substr(slash+1)!=L"payload-"+handle+L".part" ||
        path.find(public_api_?L"\\crystal-reference-":L"\\crystal-rruff-")==std::wstring::npos ||
        GetFileAttributesW(path.c_str())!=INVALID_FILE_ATTRIBUTES || limit_<=0 ||
        FAILED(offer_->put_ResultFilePath(path.c_str()))) {
      Cancel(); return false;
    }
    staged_=path;
    const auto report=[weak=weak_from_this(),id=serial_](ICoreWebView2DownloadOperation* op,
                                                         IUnknown*)->HRESULT{
      auto self=weak.lock();
      if (self && self->serial_==id && self->download_.Get()==op) self->Status();
      return S_OK;
    };
    EventRegistrationToken token{};
    if (FAILED(download_->add_BytesReceivedChanged(
            Callback<ICoreWebView2BytesReceivedChangedEventHandler>(report).Get(),&token)) ||
        FAILED(download_->add_StateChanged(
            Callback<ICoreWebView2StateChangedEventHandler>(report).Get(),&token))) {
      Cancel(); return false;
    }
    auto done=std::move(defer_);
    offer_.Reset();
    if (FAILED(done->Complete())) { Cancel(); return false; }
    Status(true);
    return true;
  }

  void SetBounds() {
    if (!controller_) return;
    controller_->put_Bounds(bounds_);
    controller_->put_IsVisible(visible_ && bounds_.right>bounds_.left && bounds_.bottom>bounds_.top);
    controller_->NotifyParentWindowPositionChanged();
  }

  void Handle(const std::string& op,const Map& m,std::unique_ptr<Reply> result) {
    if (public_api_ && (op=="page" || op=="pdf" || op=="navigate")) {
      result->NotImplemented(); return;
    }
    if (op=="pdf") {
      RenderRruffPdf(Wide(Field(m,"path")),static_cast<int>(Number(m,"page")),
                     std::move(result),weak_from_this());
      return;
    } else if (op=="create") {
      visible_=false;
      Open(m);
    } else if (session_.empty() || Field(m,"view")!=session_) {
      result->Success();
      return;
    } else if (op=="close") {
      Close();
    } else if (op=="bounds") {
      bounds_={static_cast<LONG>(Number(m,"left")),static_cast<LONG>(Number(m,"top")),
               static_cast<LONG>(Number(m,"right")),static_cast<LONG>(Number(m,"bottom"))};
      visible_=true;
      SetBounds();
    } else if (op=="hide") {
      visible_=false;
      SetBounds();
    } else if (op=="cancel") {
      if (!Number(m,"serial") || serial_==Number(m,"serial")) {
        Cancel();
        if (!portal_hosts_.empty()) delivered_=false;
      }
    } else if (op=="accept") {
      result->Success(Value(Accept(m)));
      return;
    } else if (op=="resume") {
      if (download_ && serial_==Number(m,"serial") && SUCCEEDED(download_->Resume())) Status(true);
      else Emit("interrupted",{{Value("serial"),Value(serial_)}});
    } else if (!view_) {
      result->Error("not_ready","WebView2");
      return;
    } else if (op=="navigate") {
      Go(Field(m,"url"));
    } else if (op=="retry" && public_api_ && portal_hosts_.empty()) {
      if (!delivered_) Go(target_);
    } else if (op=="reload") {
      view_->Reload();
    } else if (op=="back") {
      view_->GoBack();
    } else if (op=="stop") {
      view_->Stop();
    } else if (op=="page") {
      // Only the native Dart UI can invoke this channel. The page cannot call
      // host code, and results are never treated as filesystem paths or scripts.
      const auto script=Wide(Field(m,"script"));
      if (script.empty() || script.size()>32000 || !Official(Current(view_.Get()))) {
        result->Error("blocked","RRUFF");
        return;
      }
      auto answer=std::shared_ptr<Reply>(std::move(result));
      auto cb=Callback<ICoreWebView2ExecuteScriptCompletedHandler>(
          [answer,weak=weak_from_this(),id=generation_,nav=navigation_](HRESULT status,LPCWSTR json)->HRESULT{
            auto owner=weak.lock();
            if (!owner) return S_OK;
            if (owner->generation_==id && owner->navigation_==nav &&
                SUCCEEDED(status) && json && wcslen(json)<256000)
              answer->Success(Value(Utf8FromUtf16(json)));
            else answer->Success();
            return S_OK;
          });
      if (FAILED(view_->ExecuteScript(script.c_str(),cb.Get()))) answer->Error("page","RRUFF");
      return;
    } else {
      result->NotImplemented();
      return;
    }
    result->Success();
  }

  HWND parent_;
  Channel channel_;
  const bool public_api_;
  bool delivered_=false;
  std::string target_,origin_,portal_hosts_;
  RECT bounds_{};
  bool visible_=false;
  uint64_t generation_=0;
  UINT64 navigation_=0;
  int status_=0,retry_after_=0;
  std::string pending_url_;
  int64_t serial_=0,limit_=0;
  ULONGLONG last_=0;
  std::string session_;
  std::wstring staged_;
  ComPtr<ICoreWebView2Controller> controller_;
  ComPtr<ICoreWebView2> view_;
  ComPtr<ICoreWebView2DownloadStartingEventArgs> offer_;
  ComPtr<ICoreWebView2DownloadOperation> download_;
  ComPtr<ICoreWebView2Deferral> defer_;
};

std::shared_ptr<RruffBrowser> RegisterRruffBrowser(
    flutter::BinaryMessenger* messenger, HWND parent, bool public_api) {
  auto browser=std::make_shared<RruffBrowser>(messenger,parent,public_api);
  browser->Register();
  return browser;
}
