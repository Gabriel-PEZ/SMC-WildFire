import numpy as np

# Okabe-Ito palette matching overleaf/demo.tex
COLORS = {
    "Observation": "#111111",
    "FARSITE": "#808080",
    "Bootstrap": "#D55E00",
    "Guided": "#0072B2",
    "EnSF": "#009E73",
}


def tracer_contour(ax, contour, nom=None, couleur=None, **style):
    # on referme le polygone en rajoutant le premier sommet à la fin
    ferme = np.vstack([contour, contour[0]])
    ax.plot(ferme[:, 0], ferme[:, 1], label=nom, color=couleur, **style)
