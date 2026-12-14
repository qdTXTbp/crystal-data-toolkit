# -*- coding: utf-8 -*-
"""绘图参数默认值与合并规则（纯数据，无 GUI）。"""

_PLOT_DEFAULT = {
    "x_step": 200.0,
    "x_start": None,
    "x_min": None,
    "x_max": None,
    "y_min": None,
    "y_max": None,
    "show_y_ticks": False,
    "show_grid": True,
    "tick_in": False,
    "minor_ticks": False,
    "frame_box": False,
    "show_title": True,
    "annotate_peaks": True,
    "peak_min_dist": 20.0,
    "peak_thresh_pct": 7.0,
    "peak_label_rel": False,
    "peak_dash_line": True,
    "peak_labels": True,
    "smooth_window": 1,
    "smooth_mode": "mean",
    "despike": False,
    "despike_window": 5,
    "despike_thresh": 8.0,
    "baseline": "none",
    "baseline_window": 60.0,
    "baseline_degree": 5,
    "baseline_iters": 20,
    "ir_correct": "none",
    "title_text": "",
    "x_label": "",
    "y_label": "",
    "derivative": 0,
    "normalize": "none",
    "calib_pairs": None,
    "apply_to_data": False,
    "fit_shape": "voigt",
    "fit_peaks": False,
    "fig_width": 1600,
    "fig_height": 900,
    "manual_peaks": None,
    "hidden_peaks": None,
    "mineral_name": None,
    "stack_offset": 1.0,
    "stacked": False,
    "merge_peak_labels": False,
    "peak_merge_tol": None,
    "peak_marks": None,
    # 图例位置：right（绘图区右侧留白，默认，永不压谱线）/ top / bottom /
    # inside（图内自由位置，legend_xy 是比例坐标，可在叠加图预览窗口里拖）/ none
    "legend_pos": "right",
    "legend_xy": None,
}

def _plot_opts(plot=None):
    opts = dict(_PLOT_DEFAULT)
    if plot:
        for k in _PLOT_DEFAULT:
            if k in plot and plot[k] is not None:
                opts[k] = plot[k]
    return opts
