"""XeLaTeX source shared by archived workflow reports and standalone tables."""
from io import StringIO
import re

from tablekit import latex_escape

_PREAMBLE = r"""% UTF-8. Run XeLaTeX twice. Compile in a separate directory without shell escape.
\documentclass[UTF8,a4paper]{ctexart}
\usepackage[margin=18mm]{geometry}
\usepackage{graphicx,longtable,booktabs,array}
\IfFontExistsTF{Crystal Serif SC}{\setCJKmainfont{Crystal Serif SC}}{%
  \IfFontExistsTF{Source Han Serif SC}{\setCJKmainfont{Source Han Serif SC}}{%
    \IfFontExistsTF{Noto Serif SC}{\setCJKmainfont{Noto Serif SC}}{}}}
% U+2B7F7 is absent from Source Han Serif SC. Use a local CJK fallback.
\ifdefined\setCJKfallbackfamilyfont
  \xeCJKsetup{FallBack=true}
  \IfFontExistsTF{Crystal Sans SC}{\setCJKfallbackfamilyfont{\CJKrmdefault}{Crystal Sans SC}}{%
    \IfFontExistsTF{Source Han Sans SC}{\setCJKfallbackfamilyfont{\CJKrmdefault}{Source Han Sans SC}}{%
      \IfFontExistsTF{Noto Sans SC}{\setCJKfallbackfamilyfont{\CJKrmdefault}{Noto Sans SC}}{%
        \IfFontExistsTF{SimSun-ExtB}{\setCJKfallbackfamilyfont{\CJKrmdefault}{SimSun-ExtB}}{}}}}
\fi
\setlength{\tabcolsep}{2pt}
\setlength{\emergencystretch}{2em}
\setlength{\parindent}{0pt}
\setlength{\parskip}{4pt}
\renewcommand{\arraystretch}{1.18}
\begin{document}
"""
# Only fixed, known markup is emitted. Text from samples is always escaped.
_MATH = dict(zip("αβγδεζηθικλμνξπρστυφχψωΓΔΘΛΞΠΣΥΦΨΩ",
                 ("alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi pi rho "
                  "sigma tau upsilon phi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega").split(),
                 strict=True))
_MATH.update({"µ":"mu","±":"pm","×":"times","÷":"div","≤":"leq","≥":"geq","≈":"approx",
              "≠":"neq","∞":"infty","→":"rightarrow","←":"leftarrow","⇒":"Rightarrow",
              "∑":"sum","∫":"int","⋅":"cdot","∝":"propto","∂":"partial","∇":"nabla"})
_GLYPH = {k:r"\ensuremath{\%s}" % v for k,v in _MATH.items()}
_GLYPH.update({"−":r"\ensuremath{-}","√":r"\ensuremath{\surd}","°":r"\ensuremath{{}^{\circ}}",
               "Å":r"\AA{}","Å":r"\AA{}","ℓ":r"\ensuremath{\ell}"})
_SUP="⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾"
_SUB="₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎"
_SCRIPTS=str.maketrans(_SUP+_SUB,"0123456789+-=()"*2)
_TOKEN=re.compile(f"[{_SUP}]+|[{_SUB}]+|[a-zA-Z0-9_.:/@+~-]+|.",re.S)
_CONTROL=re.compile(r"[\x00-\x1f\x7f]+")


def text(value, width=18):
    """Allow wrapping of instrument IDs and digests without injecting visible hyphens."""
    raw=_CONTROL.sub(" ",str(value))
    if raw.isascii() and len(raw)<=width:
        return latex_escape(raw)
    out=[]
    for m in _TOKEN.finditer(raw):
        token=m[0]
        if token[0] in _SUP+_SUB:
            mark="^" if token[0] in _SUP else "_"
            out.append(r"\ensuremath{{}%s{%s}}" % (mark,token.translate(_SCRIPTS)))
        elif token in _GLYPH:
            out.append(_GLYPH[token])
        else:
            out.append(r"\allowbreak{}".join(latex_escape(token[i:i+width]) for i in range(0,len(token),width)))
    return "".join(out)


def _panels(head, rows):
    if len(head)<=8:
        yield "",head,rows
        return
    for start in range(0,len(head),6):
        end=min(start+6,len(head))
        label=f"（第 {start+1}–{end} 列，共 {len(head)} 列）"
        yield label,["原行",*head[start:end]],([n,*r[start:end]] for n,r in enumerate(rows,1))


def table(out, caption, head, rows, digits=None):
    """Keep all columns, repeat headers at page breaks and retain source row numbers."""
    from .result_tables import display
    for suffix,headers,values in _panels(head,rows):
        n=len(headers)
        wrap=max(4,36//n)
        def row(fields):
            return " & ".join(text(v,wrap) for v in fields)+r"\\"+"\n"
        out.write(r"\begingroup\small"+"\n")
        out.write(r"\begin{longtable}{*{%d}{>{\raggedright\arraybackslash}p{\dimexpr\linewidth/%d-2\tabcolsep-.1pt\relax}}}"%(n,n)+"\n")
        out.write(r"\multicolumn{%d}{@{}p{\linewidth}@{}}{\textbf{"%n+text(caption+suffix)+r"}}\\"+"\n")
        out.write(r"\toprule "+row(headers)+r"\midrule\endfirsthead"+"\n")
        out.write(r"\multicolumn{%d}{@{}l}{\small 续表}\\"%n+"\n")
        out.write(r"\toprule "+row(headers)+r"\midrule\endhead"+"\n")
        out.write(r"\bottomrule\endfoot"+"\n")
        for fields in values:
            out.write(row(fields if digits is None else (display(v,digits) for v in fields)))
        out.write(r"\end{longtable}\endgroup"+"\n")


def begin(title):
    out=StringIO()
    out.write(_PREAMBLE+r"\begin{center}\Large\bfseries "+text(title)+r"\end{center}"+"\n")
    return out


def finish(out):
    out.write("\\end{document}\n")
    return out.getvalue().encode()


def standalone(title, head, rows, stats_head, stats_rows, digits, note):
    out=begin(title)
    table(out,"表 1　测量与分析结果",head,rows,digits)
    if note:
        out.write(r"\par\footnotesize "+text(note)+r"\par\normalsize"+"\n")
    if stats_head:
        table(out,"表 2　统计汇总",stats_head,stats_rows,digits)
    return finish(out)


def workflow(model):
    out=begin(model["title"])
    out.write(text(model["subtitle"])+"\n"+r"\tableofcontents"+"\n")
    for typ,value,*args in model["blocks"]:
        if typ=="heading":
            out.write(r"\section{"+text(value.split("　",1)[1])+"}\n")
        elif typ=="table":
            table(out,value,*args)
        elif typ=="figure":
            index,=args
            out.write(r"\begin{center}\begin{minipage}{.98\linewidth}\centering"+"\n")
            out.write(r"\includegraphics[width=.9\linewidth,height=120mm,keepaspectratio]{figures/"+f"{index:04d}"+r".png}\par"+"\n")
            out.write(text(value)+r"\end{minipage}\end{center}"+"\n")
        else:
            for line in value.splitlines():
                out.write(r"\par "+text(line)+"\n")
    return finish(out)
