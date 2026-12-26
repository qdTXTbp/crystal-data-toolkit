"""Check the offline comparison, image hashes and interval counts without starting either app."""
import hashlib
import json
import statistics
from pathlib import Path, PureWindowsPath

ROOT = Path(__file__).resolve().parents[1] / "docs/观察-v5.2.0"


def check(condition, description):
    if not condition:
        raise ValueError(description)


def digest(folder, name):
    path = folder / name
    check(path.parent == folder and path.resolve(strict=True)==path, "Unexpected file reference")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def js_data(file, name):
    source = file.read_text("utf8").split("const "+name+"=", 1)[1]
    return json.JSONDecoder().raw_decode(source)[0]


def verify_first_display(folder, report):
    archive = folder / "首轮显示"
    old = json.loads((archive / "记录.json").read_text("utf8"))
    check(set(old["scenes"]) == {"StandardDisplay", "ExpertDisplay"}, "First display routes")
    saved = set()
    for key, scene in old["scenes"].items():
        frames = [event for event in scene["events"] if "frame" in event]
        check(len(frames)==scene["facts"]["frames"] and
              [e["frame"] for e in frames] ==
              [e["frame"] for e in report["scenes"][key]["events"] if "frame" in e],
              "Display frame sequence "+key)
        for event in frames:
            if "webp" in event:
                name = event["webp"]
                check(digest(archive,name)==event["webp_sha256"], "First display image "+name)
                saved.add(name)
    check(len(saved)==4 and saved=={f.name for f in archive.glob("*.webp")},
          "First display retained files")
    # Restore the replaced scenes and their one shared source in memory. The
    # archived report was serialized with Windows newlines and a trailing line.
    previous, = old["snapshots"]
    latest, = {report["scenes"][k]["snapshot"] for k in old["scenes"]}
    check(previous != latest, "Unchanged display snapshot")
    restored = dict(report)
    restored["scenes"] = {**report["scenes"], **old["scenes"]}
    restored["snapshots"] = {
        (previous if k==latest else k): (old["snapshots"][previous] if k==latest else v)
        for k,v in report["snapshots"].items()}
    text = (json.dumps(restored, ensure_ascii=False, indent=1)+"\n").replace("\n","\r\n")
    check(hashlib.sha256(text.encode()).hexdigest()==old["original_report_sha256"]==
          "f828750e6658c4883f41f9ca0b84b8a8a4c7157cf60a333a7e32b189ef58897b",
          "Original report differs outside its display scenes")
    print("First display report restored in memory, 4 prior WebP verified")


def verify(version):
    folder = ROOT / version
    pages = js_data(folder / "回放.html", "frames")
    report = json.loads((folder / "记录.json").read_text("utf8"))
    scenes = report["scenes"]
    index = {}
    frames = 0
    for case, scene in scenes.items():
        if version == "v520":
            check(scene["displayed_version"] == "5.2.0", "Displayed version "+case)
            check(all(e.get("matched") for e in scene["events"] if "frame" in e),
                  "Missed frame "+case)
        if "snapshot" in scene:
            check(scene["snapshot"] in report["snapshots"], "Missing origin for "+case)
        saved = [e for e in scene["events"] if "frame" in e]
        check(len(saved) == scene["facts"]["frames"], "Frame count changed for "+case)
        frames += len(saved)
        for e in saved:
            if "webp" not in e:
                continue
            name = e["webp"]
            check(name not in index and digest(folder, name)==e["webp_sha256"], "Bad image "+name)
            index[name] = (case, e["step"], e["ms"])
    check(len(pages)==len(index) and set(index)=={f.name for f in folder.glob("*.webp")},
          "Missing or unindexed image")
    for _, case, step, _, file, elapsed, *_ in pages:
        check(index.pop(file)==(case,step,elapsed), "Replay lookup "+file)
    for interval in report.get("intervals", []):
        for mode in ["Standard", "Expert"]:
            first,last = interval[mode.lower()+"_steps"]
            key = mode+interval["scene"]
            events = [e for e in scenes[key]["events"] if ("start" in e or "frame" in e)
                      and first <= e["step"] <= last]
            check([e["action"][0] for e in events if "start" in e]==interval["actions"] and
                  events[-1]["ms"]-events[0]["ms"]==interval[mode+"_ms"], "Segment "+key)
    if version=="v510":
        for row in scenes["spectra"]["facts"]["exports"].values():
            check(digest(folder,row["attachment"])==row["sha256"], "Old selection export")
    else:
        verify_first_display(folder,report)
        pair = scenes["StandardExport"]["facts"]["exports"]
        for fmt, checksum in pair["digests"].items():
            check(digest(folder, "selection."+fmt)==checksum, "New selection export")
        for mode in ["Standard","Expert"]:
            facts = scenes[mode+"Raman"]["facts"]
            check(facts["archive_params_sha256"]==facts["export_params_sha256"], "Archive metadata")
            check(facts["peaks"]["x"]==[464,608], "Teaching peaks")
            check(scenes[mode+"Export"]["facts"]["exports"]["points"]==55, "Selected points")
            for key, entries, refs in [("Publication",13,1),("Panels",14,2),("Report",1,2)]:
                item = scenes[mode+key]["facts"]
                proof = item["proof"]
                ids = {v["id"] for v in item["results"]}
                check(proof["entries"] == entries and len(set(proof["references"])) == refs
                      and set(proof["references"]) <= ids, "Proof references "+key)
            selection = scenes[mode+"Export"]["facts"]["exports"]
            check(selection["other_points"] == 127 and selection["restored_from"],
                  "Changed and restored source range")
            screens = [e for e in scenes[mode+"Display"]["events"] if "commands" in e]
            expected = {"run-preprocess","run-peaks","run-fit","run-spectrum.export",
                        "run-spectrum.compare","spectrum-layers"}
            check(len(screens) == 12 and all(expected <= set(v["commands"]) for v in screens),
                  "Screen command visibility")
            seen = set()
            for entry in screens:
                data = entry["toolbar"]
                w, h = data["screen_px"]
                scale = data["scale_percent"]
                seen.add((w,h,scale))
                check(data["logical_px"] == [w*100//scale,h*100//scale], "Logical screen size")
                details = data["details"]
                if data["logical_px"] == [683,384]:
                    visible, alerts, source = (details[k] for k in (
                        "spectrum-visible-range","spectrum-alerts","source-details-open"))
                    check(all(x["hit"] and x["inside"] and x["enabled"] for x in
                              (visible,alerts,source)), "Short screen range, alerts or source unavailable")
                    check(not visible["elided"] and "407.8427" in visible["value"] and
                          "490.4634" in visible["value"] and "55 点" in visible["value"] and
                          "2" in alerts["value"] and source["has_source"] and not source["caption_elided"] and
                          details["chart_height"] > 100, "Short screen range, alerts or chart")
                if data["logical_px"] in ([1092,614],[910,512]):
                    low, high = details["scope-low"], details["scope-high"]
                    check(low["value"]=="407.84267241379314" and high["value"]=="490.4633620689655" and
                          all(x["hit"] and x["inside"] and x["text_width"] <= x["content_width"]+.01
                              for x in (low,high)) and low["bounds"][3] <= high["bounds"][1],
                          "Long range inputs clipped, unreachable or side by side")
                tab = data["active_document"]
                check(tab.get("name") == "demo.csv" and tab["title_hit"] and tab["close_hit"],
                      "Document title or close button clipped")
                check(tab["kind"] == ("menu" if data["logical_px"] == [683,384] else "tab"),
                      "Unexpected document navigation")
                if tab["kind"] == "tab":
                    left, top, right, bottom = tab["bounds"]
                    x0,y0,x1,y1 = tab["viewport"]
                    check(not tab["elided"] and x0-.01 <= left < right <= x1+.01 and
                          y0-.01 <= top < bottom <= y1+.01, "Active tab outside viewport")
                else:
                    check(tab["kind"] == "menu" and tab["returned"], "Document menu unavailable")
                for button in ["run-spectrum.compare","spectrum-layers"]:
                    target = data[button]
                    check(target["hit"] and target["opened"] and target["returned"] and
                          min(target["size"]) > 0, "Unreachable toolbar action "+button)
                    if target["name"] == "视图":
                        check(target["modes"] == ["框选","缩放","平移","复位视野"], "View menu")
                overlay, layers = data["run-spectrum.compare"], data["spectrum-layers"]
                short = data["logical_px"] == [683,384]
                check(overlay["label_visible"] and overlay["size"] == [69,32],
                      "Overlay label or size")
                check(layers["label_visible"] == short and
                      layers["size"] == ([63.5,32] if short else [48,48]), "Layer presentation")
            check(seen == {(w,h,s) for w,h in ((2560,1440),(1920,1080),(1366,768))
                           for s in (100,125,150,200)}, "Display matrix")
            prior = report["toolbar_before"]["modes"][mode]
            missed = {e["frame"][3:] for e in prior if "run-spectrum.compare" not in e["commands"]}
            check(missed == {"1366-125","1366-150","1366-200"}, "Baseline display evidence")
            guide = scenes[mode+"Guide"]["facts"]
            check(guide["guide"]["clicks"] == 7 and guide["guide"]["version"] == 2 and
                  guide["peaks"]["prepared"] == guide["peaks"]["parent"] and
                  guide["peaks"]["x"] == [464,608], "Guided archive")
            model = scenes[mode+"Models1366"]["facts"]["models"]
            check(model["bad-qc"]["displayed"] is None and model["outside"]["displayed"] is None and
                  abs(model["linear"]["displayed"]-5) < 1e-8 and abs(model["pls"]["displayed"]-3.75) < 1e-8,
                  "Model readings")
            image = scenes[mode+"Micro1366"]["facts"]
            check(abs(image["length_um"]-120)<1e-8 and abs(image["area_um2"]-7200)<1e-8 and
                  image["linked_zoom"] > 1, "Scale or geometry")
    print(version, len(scenes), "scenes,", frames, "frames,", len(pages), "verified WebP")
    return pages


def verify_candidate(prefix=""):
    folder = ROOT / "v520"
    receipts = json.loads((folder / (prefix+"原生.json")).read_text("utf8"))
    origins = receipts["origins"]
    artifacts = receipts["package"]
    package = artifacts["CrystalDataToolkit-v5.2.0-windows-portable.zip"]
    installer = artifacts["CrystalDataToolkit-v5.2.0-windows-setup.exe"]
    manifest = artifacts["SHA256SUMS.txt"]["sha256"]
    check(len(installer["sha256"]) == len(package["sha256"]) == len(manifest) == 64 and
          min(installer["bytes"], package["bytes"]) > 0, "Package checksums")
    if prefix:
        check(manifest=="6712e9824da91689bb35a9950ef7753aa8f717662fe89d93acba29b64beb317e" and
              origins["native"]["candidate"]=="candidate-v5.2.0-of9rhy55" and
              origins["native"]["app_so"]=="9271a1cb5b2acc1c65f59f77e453c48bf8e91a1e0e81c659cdbfffd096d0c0f9",
              "Different revision checksums or production application")
    for route, record in receipts["receipts"].items():
        check(origins[route]["sha256sums"] == manifest and
              origins[route]["portable_zip"] == package["sha256"], "Staged ZIP "+route)
        check(record["exit"] == 0 and record["marker"] == "closed" and
              record["desktop"] == "inactive" and record["home_ms"] >= record["ready_ms"] > 0,
              "Isolated startup and shutdown "+route)
    native = receipts["receipts"]["native"]
    drop = receipts["receipts"]["drop"]
    p = native["verified"]
    check(p["prepared"] == p["parent"] and p["x"] == [464,608] and
          native["archive_ms"] > native["home_ms"] and native["archive"] == "已归档 · v2",
          "Archived Raman lineage")
    check(drop["cancelled"] and drop["verified"]["records"] == {
              "projects":0, "assets":0, "results":0, "outputs":0} and
          drop["back_ms"] > drop["review_ms"] > drop["post_drop_ms"] >= drop["home_ms"],
          "Cancelled drop must not import")
    multi = receipts["receipts"]["drop-multi"]
    check(multi["cancelled"] and multi["drop_count"] == 2 and
          len(set(multi["list_checked"])) == 2 and
          multi["list_checked"] == [f["file"] for f in multi["verified"]["files"]] and
          multi["verified"]["records"] == drop["verified"]["records"] and
          multi["back_ms"] > multi["list_ms"] >= multi["review_ms"] > multi["post_drop_ms"],
          "Multi-file preview and cancellation")
    pair = json.loads((folder / ("复核-性能.json" if prefix else "性能-同轮复测.json")).read_text("utf8"))
    for key in ("sha256sums","portable_zip","application","server","app_so"):
        check(origins["native"][key] == origins["drop"][key] == origins["drop-multi"][key] == pair["v520Frozen"]["origin"][key],
              "Different candidate "+key)
    watch = json.loads((folder / "性能-开发复测.json").read_text("utf8"))
    if not prefix:
        for key in ("probe_app_so","server","program","inputs_sha256"):
            check(pair["v510Frozen"]["origin"][key] == watch["v510"]["origin"][key],
                  "Different baseline probe "+key)
    else:
        previous = json.loads((folder / "性能-同轮复测.json").read_text("utf8"))
        for key in ("app_so","probe_app_so","sha256sums","portable_zip"):
            check(pair["v520Frozen"]["origin"][key] != previous["v520Frozen"]["origin"][key],
                  "Expected changed UI build "+key)
        for label, trial in pair.items():
            ball = trial["million"]["ball_stick"]
            check(ball["scope"]=="HomePage/Struct3View" and
                  ball["verified_scope"]=="CrystalStudioView/Struct3View",
                  "Parent view for the active sample CIF "+label)
            for kind, width, height in [("crystal_sync",1203.2,493.8),("ball_stick",701.2,424.8)]:
                view = trial["million"][kind]
                check(abs(view["logical_width"]-width)<.01 and
                      abs(view["logical_height"]-height)<.01, "Revision canvas size "+kind)
    origins_by_run = json.loads((folder / (prefix+"探针来源.json")).read_text("utf8"))
    if prefix:
        check(set(pair)==set(origins_by_run)=={"v520Frozen","v520Frozen2"},
              "Run count for final candidate")
        original = origins_by_run["v520Frozen"]
        prior = json.loads((folder / "探针来源.json").read_text("utf8"))["v520Frozen"]
        scope = original["scope_check"]
        check(prior["inputs"][scope["file"]] == scope["reverted_scope_only_sha256"] and
              prior["inputs"][scope["file"]] != original["inputs"][scope["file"]] and
              len(scope["_rotate_sha256"])==64 and scope["_rotate_bytes"]>0 and
              all(prior["inputs"][k]==original["inputs"][k] for k in scope["unchanged_drivers"]),
              "Same timing method with verified crystal parent")
        repeated = pair["v520Frozen2"]["origin"]
        check(repeated["original_origin"]==original["origin_sha256"] and
              repeated["original_payload"]==original["payload_sha256"],
              "Repeat must check original inputs and runtime")
    def stamp(data):
        return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",",":")).encode()).hexdigest()
    for key, run in origins_by_run.items():
        build = origins_by_run["v510Build" if key.startswith("v510") else "v520Frozen"]
        manifest = build["inputs"]
        application = {name:digest for name,digest in manifest.items()
                       if name.startswith("lib/") and name.endswith(".dart")}
        if prefix:
            # Display's source digest uses Windows file order and POSIX separators.
            sessions = json.loads((folder / "记录.json").read_text("utf8"))
            summary = hashlib.sha256("".join(
                f"{name} {application[name]}\n" for name in sorted(application, key=PureWindowsPath)
            ).encode()).hexdigest()
            for mode in ["StandardDisplay","ExpertDisplay"]:
                source = sessions["snapshots"][sessions["scenes"][mode]["snapshot"]]["ui"]
                check(source["tree_sha256"]==summary and source["dart_files"]==len(application),
                      "Different Dart sources from the final Display check "+mode)
        check(build["input_verified"] and build["probe_verified"] and
              stamp(manifest) == run["inputs_sha256"] and
              stamp(application) == run["app_dart_sha256"] and
              stamp(build["payload"]) == run["payload_sha256"] and
              len(application) == run["app_dart_count"] and
              len(manifest) == run["input_count"] and len(build["payload"]) == run["payload_count"],
              "Staged file fingerprints "+key)
        origin = watch["v510"]["origin"] if key == "v510Build" else pair[key]["origin"]
        check(origin["app_so"] == run["release_app_so"] != run["probe_app_so"] and
              origin["probe_app_so"] == run["probe_app_so"] == build["payload"]["data/app.so"] and
              origin["server"] == run["server"] and
              origin["program"] == run["client_exe"] == build["payload"]["crystal_ui.exe"] and
              origin["inputs_sha256"] == run["inputs_sha256"], "Staged binaries "+key)

    from observe52_feedback import verify as verify_feedback
    feedback = json.loads((folder / (prefix+"暖机反馈.json")).read_text("utf8"))
    check(set(feedback) == {label for label in pair if label.startswith("v520")},
          "Feedback run sequence")
    for label, report in feedback.items():
        check(verify_feedback(report) == report["statistics"], "Warm input latency "+label)
        check(report["sha256"] == pair[label]["small"]["inputs_sha256"][0],
              "Different 100k first input")
        check(all(report[k] == pair[label]["origin"][k] for k in
                  ("feedback_driver","probe_app_so","server")), "Feedback probe "+label)
    for label, run in pair.items():
        reference = pair[label[:4]+"Frozen"]["origin"]
        check(all(reference[key] == run["origin"][key] for key in (
              "program","server","inputs_sha256","probe_app_so","portable_zip","application","app_so")),
              "Different reused build "+label)
        for group in ("small","million"):
            data = run[group]
            samples = data["spectrum_trials"]
            for field, stats in data["time_profiles"].items():
                values = [row[field] if field != "request_to_plot_ms" else
                          row["interactive_ms"]-row["analysis_request_ms"] for row in samples]
                check(stats == {"first_ms":round(values[0],3), "median_ms":round(statistics.median(values),3),
                                "max_ms":round(max(values),3), "p95_ms":round(max(values),3)},
                      "First and tail times "+label+" "+group+" "+field)
    print(origins["native"]["candidate"], "native receipts and", len(feedback), "warm feedback runs checked")
    return pair


def verify_performance():
    with (ROOT / "v510/性能.json").open(encoding="utf8") as fp:
        baseline = json.load(fp)
    with (ROOT / "v520/性能-开发复测.json").open(encoding="utf8") as fp:
        trials = json.load(fp)
    candidate = verify_candidate()
    revised = verify_candidate("复核-")
    runs = {"baseline": baseline, **trials, **candidate,
            **{k+"Revised":v for k,v in revised.items()}}
    for label, trial in runs.items():
        for group in ("small", "million"):
            if group == "small" and label == "v510Repeat":
                continue
            scope = label+" "+group
            data = trial[group]
            rows = data["spectrum_trials"]
            inputs = [row["sha256"] for row in rows]
            check(len(rows) == len(set(inputs)) == 5 and
                  inputs == data["inputs_sha256"] == baseline[group]["inputs_sha256"],
                  "Input hashes "+scope)
            x = 50000 if group == "small" else 500000
            check(all(row["probe_x"] == x and row["probe_y"] == 11 and
                      0 < row["flutter_peak_rss_bytes"] <= data["flutter_peak_rss_bytes"]
                      for row in rows), "Working set or original values "+scope)
            for field, reported in data["timing_medians"].items():
                check(abs(statistics.median(row[field] for row in rows)-reported) < .001,
                      "Timing "+scope+" "+field)
            if group == "small":
                continue
            check(all(row["count"] == 1000000 and row["integrated_area"] == 1000009
                      for row in rows), "Million point integral "+scope)
            check(data["cif_sha256"] == baseline[group]["cif_sha256"], "CIF input "+scope)
            for renderer, bonds in [("crystal_sync", 0), ("ball_stick", 2700)]:
                r = data[renderer]
                fps = 1e6*r["rasterized_frames"]/r["elapsed_us"]
                check(r["elapsed_us"] >= 12000000 and r["input"] == "synthetic-cif-pointer-drag" and
                      2 <= r["rasterized_frames"] <= r["camera_frames"] ==
                      r["animation_callbacks"] <= r["pointer_moves"] and
                      r["meets_30fps"] == (fps >= 30), "Gesture counts "+scope+" "+renderer)
                check(r["atoms"] == 1000 and r["bonds"] == bonds and
                      abs(fps-r["fps"]) < 1e-6, "Rotation "+scope+" "+renderer)
    print(len(runs), "performance records checked")


def main():
    old = verify("v510")
    current = verify("v520")
    rows = js_data(ROOT / "逐页对照.html", "rows")
    for name, _, before, standard, expert in rows:
        for (page, file, caption), source in [(before, old), (standard,current), (expert,current)]:
            check(1 <= page <= len(source) and source[page-1][3:5]==[caption,file], "Pair "+name)
    print(len(rows), "page pairs in both modes")
    verify_performance()


if __name__ == "__main__":
    main()
