import 'package:flutter/material.dart';

/// Single source for icon identity across the toolbar, navigation and palette.
/// A missing ID is a wiring error. Never replace it with another tool's icon.
/// Scientific glyphs are authored in tool/science_icons.py.
const _family = 'Crystal Science';

const scienceDistance = IconData(0xe058, fontFamily: _family);
const scienceAngle = IconData(0xe059, fontFamily: _family);
const scienceTorsion = IconData(0xe05a, fontFamily: _family);
const scienceProjection = IconData(0xe05b, fontFamily: _family);
const scienceSupercell = IconData(0xe05c, fontFamily: _family);
const sciencePickAtom = IconData(0xe05d, fontFamily: _family);
const scienceSectionPlane = IconData(0xe05e, fontFamily: _family);
const scienceAtomicStyle = IconData(0xe05f, fontFamily: _family);

const sciencePerspective = IconData(0xe060, fontFamily: _family);
const scienceRamanTrace = IconData(0xe061, fontFamily: _family);
const scienceInfraredTrace = IconData(0xe062, fontFamily: _family);
const scienceVisibleTrace = IconData(0xe063, fontFamily: _family);
const scienceDiffractogram = IconData(0xe064, fontFamily: _family);
const scienceCrystalFile = IconData(0xe065, fontFamily: _family);
const scienceRefinementFile = IconData(0xe066, fontFamily: _family);
const scienceObjectTree = IconData(0xe067, fontFamily: _family);
const scienceSeedPeak = IconData(0xe068, fontFamily: _family);

const commandIcons = <String, IconData>{
  // Literal code points keep these glyphs in Flutter's release subset.
  'pearl_images': IconData(0xe069, fontFamily: _family),
  'lab_pairs': IconData(0xe06a, fontFamily: _family),
  'habit_sketch': IconData(0xe06b, fontFamily: _family),
  'micro_insets': IconData(0xe06c, fontFamily: _family),
  'eos_fit': IconData(0xe06d, fontFamily: _family),
  'strain_tensor': IconData(0xe06e, fontFamily: _family),
  'emission_cie': IconData(0xe06f, fontFamily: _family),
  'libs_pca': IconData(0xe070, fontFamily: _family),
  'mossbauer': IconData(0xe071, fontFamily: _family),
  'tilt_modes': IconData(0xe072, fontFamily: _family),
  'sample_map': IconData(0xe073, fontFamily: _family),
  'kriging': IconData(0xe074, fontFamily: _family),
  'tas': IconData(0xe075, fontFamily: _family),
  'tw_concordia': IconData(0xe076, fontFamily: _family),
  'luhf_isochron': IconData(0xe077, fontFamily: _family),
  'reciprocal_volume': IconData(0xe078, fontFamily: _family),
  'spectral_volume': IconData(0xe079, fontFamily: _family),
  'phosphorescence': IconData(0xe07a, fontFamily: _family),
  'element_screen': IconData(0xe07b, fontFamily: _family),
  'adp_table': IconData(0xe07c, fontFamily: _family),
  'adp_ellipsoids': IconData(0xe07d, fontFamily: _family),
  'coordination_ivton': IconData(0xe07e, fontFamily: _family),

  // workspace
  'home': Icons.space_dashboard_outlined,
  'command.search': Icons.search,
  'sample.tasks': Icons.task_alt,
  'sample.resume': Icons.snippet_folder_outlined,

  // examples
  'example.raman': IconData(0xe000, fontFamily: _family),
  'example.xrd': IconData(0xe001, fontFamily: _family),
  'example.gem': IconData(0xe002, fontFamily: _family),

  // samples
  'data': Icons.folder_open_outlined,
  'sample.new': Icons.create_new_folder_outlined,
  'import': Icons.note_add_outlined,
  'source': Icons.find_in_page_outlined,
  'open': Icons.open_in_new,
  'table': Icons.table_chart_outlined,

  // documents
  'doc.next': Icons.navigate_next,
  'doc.previous': Icons.navigate_before,
  'doc.close': Icons.web_asset_off_outlined,
  'doc.reopen': Icons.restore_page_outlined,
  'doc.pin': Icons.push_pin_outlined,
  'doc.tree': Icons.account_tree_outlined,
  'doc.info': Icons.tune,
  'doc.swap': Icons.swap_horiz,
  'doc.reset': Icons.view_sidebar_outlined,

  // instruments
  'inbox': Icons.move_to_inbox_outlined,
  'inbox.watch': Icons.folder_special_outlined,
  'inbox.profiles': Icons.sensors,
  'instrument_method': Icons.receipt_long_outlined,
  'source.reread': Icons.refresh,

  // files
  'files': Icons.folder_copy_outlined,
  'quick.add': Icons.post_add,
  'quick.folder': Icons.drive_folder_upload_outlined,
  'quick.archive': Icons.inventory_2_outlined,
  'quick.recent': Icons.history,
  'quick.group': Icons.topic_outlined,
  'quick.sheet': Icons.table_rows_outlined,

  // spectra
  'preprocess': Icons.filter_alt_outlined,
  'peaks': IconData(0xe003, fontFamily: _family),
  'fit': IconData(0xe004, fontFamily: _family),
  'spectrum.range': IconData(0xe005, fontFamily: _family),
  'spectrum.baseline': IconData(0xe006, fontFamily: _family),
  'spectrum.smooth': IconData(0xe007, fontFamily: _family),
  'spectrum.normalize': IconData(0xe008, fontFamily: _family),
  'spectrum.preview': Icons.visibility_outlined,
  'spectrum.apply': Icons.check_circle_outline,
  'spectrum.archive': Icons.archive_outlined,
  'spectrum.compare': IconData(0xe009, fontFamily: _family),
  'spectrum.undo': Icons.undo,
  'spectrum.redo': Icons.redo,
  'spectrum.discard': Icons.delete_outline,
  'spectrum.continuePeaks': IconData(0xe00a, fontFamily: _family),
  'spectrum.continueFit': IconData(0xe00b, fontFamily: _family),
  'spectrum.advancedPreprocess': Icons.settings_input_component_outlined,
  'spectrum.advancedPeaks': IconData(0xe00c, fontFamily: _family),
  'spectrum.advancedFit': IconData(0xe00d, fontFamily: _family),
  'absorption': IconData(0xe00e, fontFamily: _family),
  'absorption_bands': IconData(0xe00f, fontFamily: _family),
  'beam_correction': IconData(0xe010, fontFamily: _family),
  'series_trend': IconData(0xe011, fontFamily: _family),
  'baselines': IconData(0xe012, fontFamily: _family),
  'spectral_map': IconData(0xe013, fontFamily: _family),
  'joint_fit': IconData(0xe014, fontFamily: _family),
  'result.methods': Icons.compare_arrows,
  'result.baselines': IconData(0xe015, fontFamily: _family),
  'result.peaks.none': IconData(0xe016, fontFamily: _family),
  'result.peaks.linear': IconData(0xe017, fontFamily: _family),
  'result.peaks.asls': IconData(0xe018, fontFamily: _family),
  'result.peaks.snip': IconData(0xe019, fontFamily: _family),
  'result.seriesTable': Icons.view_list_outlined,
  'result.derived': Icons.call_split,
  'quick.fit': IconData(0xe01a, fontFamily: _family),
  'quick.fitRange': IconData(0xe01b, fontFamily: _family),
  'quick.peaks': IconData(0xe01c, fontFamily: _family),
  'quick.peakTable': IconData(0xe01d, fontFamily: _family),
  'quick.average': IconData(0xe01e, fontFamily: _family),
  'quick.subtract': Icons.remove_circle_outline,
  'quick.subtract_k': Icons.exposure,
  'quick.concat': IconData(0xe01f, fontFamily: _family),
  'quick.replace': Icons.find_replace,

  // crystal
  'structure': Icons.view_in_ar_outlined,
  'cif': IconData(0xe020, fontFamily: _family),
  'crystal': IconData(0xe021, fontFamily: _family),
  'crystal_view': IconData(0xe022, fontFamily: _family),
  'section': IconData(0xe023, fontFamily: _family),
  'lattice': IconData(0xe024, fontFamily: _family),
  'cell': IconData(0xe025, fontFamily: _family),
  'sites': IconData(0xe026, fontFamily: _family),
  'quick.snapshot': Icons.photo_camera_outlined,
  'quick.molecule': IconData(0xe027, fontFamily: _family),

  // xrd
  'simulate': IconData(0xe028, fontFamily: _family),
  'xrd.compare': IconData(0xe029, fontFamily: _family),
  'xrd': IconData(0xe02a, fontFamily: _family),
  'xrd.annotate': IconData(0xe02b, fontFamily: _family),
  'xrd.difference': IconData(0xe02c, fontFamily: _family),
  'components': IconData(0xe080, fontFamily: _family),
  'gsas_refine': IconData(0xe07f, fontFamily: _family),
  'gsas_profile': Icons.import_export,
  'width_standard': IconData(0xe02d, fontFamily: _family),
  'crystallite': IconData(0xe02e, fontFamily: _family),
  'cell_refine': IconData(0xe02f, fontFamily: _family),
  'quick.xrd': IconData(0xe030, fontFamily: _family),
  'quick.xrdCompare': IconData(0xe031, fontFamily: _family),

  // gem
  'observe': Icons.edit_note,
  'sample.importPhoto': Icons.add_photo_alternate_outlined,
  'micro': IconData(0xe032, fontFamily: _family),
  'compare': Icons.balance_outlined,
  'color': Icons.color_lens_outlined,

  // chemometrics
  'quant': IconData(0xe033, fontFamily: _family),
  'pls': IconData(0xe034, fontFamily: _family),
  'stats': Icons.groups_outlined,
  'spectral_stats': Icons.query_stats,
  'result.predict': Icons.online_prediction,
  'result.reconstruct': Icons.show_chart,
  'result.vendor': Icons.fact_check_outlined,
  'result.drift': IconData(0xe035, fontFamily: _family),
  'quick.quant': IconData(0xe036, fontFamily: _family),
  'quick.cluster': Icons.bubble_chart_outlined,
  'quick.similarity': IconData(0xe037, fontFamily: _family),

  // automation
  'quick': Icons.bolt_outlined,
  'batch': Icons.library_add_check_outlined,
  'workflow': Icons.hub_outlined,
  'spectrum.recipe': Icons.content_copy,
  'extensions': Icons.extension_outlined,
  'quick.batch': Icons.play_circle_outline,

  // history
  'result.diff': Icons.difference_outlined,
  'result.parent': Icons.subdirectory_arrow_left,
  'result.sheetSource': Icons.source_outlined,
  'result.template': Icons.bookmark_add_outlined,
  'result.repeat': Icons.replay,
  'result.edit': Icons.settings_suggest_outlined,

  // plot
  'plot': Icons.draw_outlined,
  'sheet_plot': Icons.insert_chart_outlined,
  'sheet_grid': IconData(0xe038, fontFamily: _family),
  'quick.ternary': Icons.change_history,
  'quick.workbench': Icons.bar_chart,
  'quick.overlay': IconData(0xe039, fontFamily: _family),
  'quick.map': IconData(0xe03a, fontFamily: _family),
  'quick.grid': Icons.view_quilt_outlined,
  'quick.element': IconData(0xe03b, fontFamily: _family),
  'quick.clearElements': Icons.format_color_reset_outlined,
  'quick.palette': Icons.colorize_outlined,

  // publication
  'publication': Icons.design_services_outlined,
  'panels': Icons.dashboard_customize_outlined,
  'paper_table': IconData(0xe03c, fontFamily: _family),
  'sheet_table': IconData(0xe03d, fontFamily: _family),
  'report': Icons.description_outlined,
  'spectrumReport': IconData(0xe03e, fontFamily: _family),
  'quick.report': Icons.article_outlined,

  // exports
  'outputs': Icons.folder_shared_outlined,
  'spectrum.export': IconData(0xe03f, fontFamily: _family),
  'result.csv': IconData(0xe040, fontFamily: _family),
  'result.json': IconData(0xe041, fontFamily: _family),
  'result.methodJson': IconData(0xe042, fontFamily: _family),
  'result.methodOriginal': Icons.file_copy_outlined,
  'result.extension': Icons.output,
  'source.signals': Icons.folder_zip_outlined,
  'source.jws': IconData(0xe043, fontFamily: _family),
  'source.jcamp': IconData(0xe044, fontFamily: _family),
  'source.opus': IconData(0xe045, fontFamily: _family),
  'source.spc': IconData(0xe046, fontFamily: _family),
  'quick.figure': IconData(0xe047, fontFamily: _family),
  'quick.panels': IconData(0xe048, fontFamily: _family),
  'quick.animation': Icons.gif_box_outlined,
  'quick.export.cif': IconData(0xe049, fontFamily: _family),
  'quick.export.html': IconData(0xe04a, fontFamily: _family),
  'quick.export.png': IconData(0xe04b, fontFamily: _family),
  'quick.export.svg': IconData(0xe04c, fontFamily: _family),
  'quick.export.pdf': Icons.picture_as_pdf_outlined,
  'quick.export.csv': IconData(0xe04d, fontFamily: _family),
  'quick.export.xlsx': IconData(0xe04e, fontFamily: _family),
  'quick.export.peaks': IconData(0xe04f, fontFamily: _family),

  // libraries
  'reference.explore': Icons.web_stories_outlined,
  'library': Icons.manage_search,
  'index': IconData(0xe050, fontFamily: _family),
  'peak.library': IconData(0xe051, fontFamily: _family),
  'gem.library': IconData(0xe052, fontFamily: _family),
  'spectrum.reference': IconData(0xe053, fontFamily: _family),
  'result.peakLibrary': IconData(0xe054, fontFamily: _family),
  'result.evidence': IconData(0xe055, fontFamily: _family),
  'rruff': Icons.travel_explore,
  'rod': Icons.screen_search_desktop_outlined,
  'quick.mineral': Icons.terrain_outlined,
  'quick.identify': IconData(0xe056, fontFamily: _family),
  'quick.identify_batch': Icons.auto_awesome_motion_outlined,
  'quick.pair': Icons.compare_outlined,
  'quick.pair_batch': Icons.view_week_outlined,
  'quick.peakSearch': IconData(0xe057, fontFamily: _family),

  // protection
  'protect': Icons.health_and_safety_outlined,
  'sample.backup': Icons.save_alt,
  'sample.restore': Icons.settings_backup_restore,
  'sample.diagnostics': Icons.bug_report_outlined,

  // preferences
  'mcp': Icons.cable_outlined,
  'setup': Icons.language,
  'data.root': Icons.drive_file_move_outlined,
  'data.folder': Icons.folder_outlined,
  'theme': Icons.contrast,
  'health': Icons.monitor_heart_outlined,
  'updates': Icons.system_update_alt,

  // guidance
  'assistant': Icons.assistant_outlined,
  'learn': Icons.school_outlined,
  'terms': Icons.style_outlined,
  'manual': Icons.menu_book_outlined,
};

IconData commandIcon(String id) =>
    commandIcons[id] ??
    (throw ArgumentError.value(id, 'id', 'Unregistered command icon'));
