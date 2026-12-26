part of 'projects.dart';

extension StudioDiffraction on ProjectsState {
  Widget _xrdEditor(Map<String, dynamic> asset) {
    final result = _result!;
    return DiffractionReview(
      key: ValueKey((id, asset['id'], result['id'])),
      asset: asset,
      result: result,
      english: widget.english,
      expert: _hub.expert,
      run: _hub.run,
    );
  }

  Widget _xrdInspector(Map<String, dynamic> asset, Widget info) =>
      DiffractionInspector(
          asset: asset,
          result: _result!,
          english: widget.english,
          metadata: info);

  Widget _modelEditor(
          Map<String, dynamic> asset, Map<String, dynamic> result) =>
      CalibrationReview(
        key: ValueKey((id, asset['id'], result['id'])),
        asset: asset,
        result: result,
        english: widget.english,
        expert: _hub.expert,
        run: _hub.run,
      );
}
