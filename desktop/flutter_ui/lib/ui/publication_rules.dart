// Keep the workspace actions and both result pickers aligned with
// publication.build and figures.package, including older project records.
bool canPublish(Map record, {bool panels = false}) {
  final operation = record['operation'];
  if (operation == 'instrument_method') return false;
  return !panels ||
      !const {'vendor_comparison', 'beam_correction'}.contains(operation);
}

List<Map> publicationRecords(List records, {bool panels = false}) => records
    .whereType<Map>()
    .where((record) => canPublish(record, panels: panels))
    .toList(growable: false);

// These plots have their own axes. They can be composed as panels, but do
// not carry the generic series used by figures.axis_key and legend_info.
const independentPlots = {'quantitation', 'pls', 'series_trend'};

/// Mirror the figure controls actually read by publication.render's drawers.
class PublicationControls {
  const PublicationControls({
    this.line = true,
    this.reverse = true,
    this.legend = true,
  });
  final bool line, reverse, legend;

  static PublicationControls? forData(Map data) {
    if (data['paper_table'] != null) return null;
    if (data['research'] case final Map info) {
      if (info['figure'] != true) return null;
      final method = info['operation'];
      final line = const {
        'emission_cie', 'mossbauer', 'tw_concordia', 'luhf_isochron',
        'eos_fit', 'tilt_modes', 'spectral_volume',
      }.contains(method);
      final legend = const {
        'phosphorescence', 'element_screen', 'lab_pairs', 'tas',
        'libs_pca', 'emission_cie', 'mossbauer', 'tw_concordia',
        'luhf_isochron', 'eos_fit', 'strain_tensor', 'reciprocal_volume',
        'spectral_volume',
      }.contains(method);
      if (!line && !legend) return null;
      return PublicationControls(line: line, reverse: false, legend: legend);
    }
    if (data['grid_plot'] case final Map grid) {
      return PublicationControls(
          line: grid['mode'] == 'waterfall', legend: false);
    }
    if (data['series_trend'] case final Map trend) {
      if (trend['valid'] == 0) return null;
      // series_plot._paths splits at most four planes. Only valid points
      // produce a path and the renderer suppresses a single-entry legend.
      final planes = <Object?>{}, plotted = <Object?>{};
      for (final row in (data['rows'] as List? ?? const [])) {
        planes.add(row['plane']);
        if (planes.length > 4) break;
        if (row['coordinate'] != null && row[trend['metric']] != null) {
          plotted.add(row['plane']);
        }
      }
      return PublicationControls(
          legend: planes.length <= 4 && plotted.length > 1);
    }
    if (data['spectral_stats'] case final Map stats) {
      if (const {'polar', 'bands'}.contains(stats['mode'])) {
        return const PublicationControls(
            line: false, reverse: false, legend: false);
      }
      return const PublicationControls();
    }
    if (data['line_width'] case final Map width) {
      if (width['mode'] == 'standard') return const PublicationControls();
      final rows = data['rows'] as List? ?? const [];
      if (!rows.any((row) => row['状态'] == '采用')) return null;
      return PublicationControls(line: width['wh'] != null, legend: false);
    }
    if (data['microscopy'] != null) {
      return const PublicationControls(reverse: false, legend: false);
    }
    if (data['section'] case final Map section) {
      final elements = {
        for (final row in data['rows'] as List? ?? const []) row['元素']
      };
      return PublicationControls(
          line: (section['selected'] as List? ?? const []).length > 1,
          reverse: false,
          legend: elements.length <= 16);
    }
    if (data['projection'] != null) {
      return const PublicationControls(reverse: false);
    }
    if (const ['gem_report', 'absorption_bands', 'cell_refinement', 'evidence']
        .any((key) => data[key] != null)) {
      return const PublicationControls(legend: false);
    }
    if (const [
      'quantitation',
      'pls',
      'vendor_comparison',
      'beam_correction',
      'colorimetry',
      'gsas_profile',
      'multiphase',
      'joint_fit',
      'preprocessing',
      'spectral_view'
    ].any((key) => data[key] != null)) {
      return const PublicationControls();
    }
    if (data['series'] case final List curves) {
      return PublicationControls(
          line: data['extension_chart'] != 'scatter',
          legend: data['facets'] != true || curves.length <= 1);
    }
    return null;
  }
}
