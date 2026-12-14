import 'dart:math' as math;

/// 结构视图的视角状态（纯计算，便于单测）。
///
/// 之前结构页只有"点选原子"一个手势，**没有拖动旋转**——图片是后端渲染的
/// 一张静态 PNG，用户当然拖不动。这里把视角抽成可测的纯数据：
/// 拖动改 yaw/pitch，滚轮改 zoom，并夹在合理范围内。
class ViewAngles {
  ViewAngles({this.yaw = 0.60, this.pitch = 0.35, this.zoom = 1.0});

  double yaw;
  double pitch;
  double zoom;

  static const double minZoom = 0.25;
  static const double maxZoom = 6.0;
  static const double maxPitch = 1.5533; // 89°

  /// 拖动像素 → 角度。灵敏度 0.010 rad/px，与 Tkinter 版一致。
  void applyDrag(double dx, double dy) {
    yaw += dx * 0.010;
    pitch = (pitch + dy * 0.010).clamp(-maxPitch, maxPitch);
  }

  /// 滚轮：向上（negative delta）放大。
  void applyWheel(double deltaY) {
    final step = deltaY > 0 ? -1 : 1;
    zoom = (zoom * math.pow(1.12, step).toDouble()).clamp(minZoom, maxZoom);
  }

  void reset() {
    yaw = 0.60;
    pitch = 0.35;
    zoom = 1.0;
  }

  /// 拼进查询串，注意保留 4 位小数（后端按 float 解析，多了没意义）。
  String query() =>
      'yaw=${yaw.toStringAsFixed(4)}&pitch=${pitch.toStringAsFixed(4)}&zoom=${zoom.toStringAsFixed(4)}';
}
