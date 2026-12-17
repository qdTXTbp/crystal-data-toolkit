"""Unit-height profiles with full FWHM and analytic whole-line areas."""
from functools import lru_cache
import math
import numpy as np

SHAPES = ("gaussian","lorentzian","pseudo_voigt","split_gaussian","voigt")
GAUSS = math.sqrt(math.pi/(4*math.log(2)))
LORENTZ = math.pi/2

# Faddeeva integral on a horizontal line below its pole. In the closed
# upper half-plane the contour never approaches the pole, even for tiny gamma.
_nodes = np.arange(-30,31)*.25 - 1.5j
_weights = (.25j/math.pi)*np.exp(-_nodes**2)


def _real_w(z):
    if np.ndim(z)==0:
        return float(np.sum(_weights/(z-_nodes)).real)
    # Avoid a points-by-nodes complex temporary for long spectra.
    out = np.zeros_like(z.real)
    for t,c in zip(_nodes,_weights):
        out += (c/(z-t)).real
    return out


@lru_cache(maxsize=512)
def voigt_scales(fraction):
    """Physical sigma, gamma and peak area for FWHM=1 and height=1.

    fraction = Lorentzian FWHM / (Gaussian FWHM + Lorentzian FWHM).
    Solve for the actual half-height point of the convolution.
    """
    if not 0<fraction<1:
        raise ValueError("Voigt 分量宽度占比需在 0 与 1 之间。")
    sigma=(1-fraction)/math.sqrt(8*math.log(2))
    gamma=fraction/2
    unit=math.sqrt(2)*sigma
    at_zero=_real_w(1j*gamma/unit)
    a,b=0.,1.
    for _ in range(46):
        m=(a+b)/2
        if _real_w((m+1j*gamma)/unit)>at_zero/2:
            a=m
        else:
            b=m
    # a+b is twice the half-height position.
    sigma/=a+b
    gamma/=a+b
    return sigma,gamma,sigma*math.sqrt(2*math.pi)/at_zero


def unit_area(pk):
    kind=pk["shape"]
    if kind=="voigt":
        return voigt_scales(pk["lorentz_fraction"])[2]
    if kind=="pseudo_voigt":
        return GAUSS+(LORENTZ-GAUSS)*pk["eta"]
    return LORENTZ if kind=="lorentzian" else GAUSS


def profile(x,pk):
    z=(x-pk["center"])/pk["fwhm"]
    kind=pk["shape"]
    h=pk["height"]
    if kind=="voigt":
        sigma,gamma,area=voigt_scales(pk["lorentz_fraction"])
        return h*area*_real_w((z+1j*gamma)/(math.sqrt(2)*sigma))/(sigma*math.sqrt(2*math.pi))
    if kind=="lorentzian":
        return h/(1+4*z*z)
    if kind=="split_gaussian":
        skew=pk["asymmetry"]
        z=z/np.where(z<0,1-skew,1+skew)
    g=np.exp(-4*math.log(2)*z*z)
    if kind=="pseudo_voigt":
        return h*((1-pk["eta"])*g+pk["eta"]/(1+4*z*z))
    return h*g
