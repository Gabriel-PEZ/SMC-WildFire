import numpy as np


def tracer_contour(ax, contour, nom=None, couleur=None, **style):
    # on referme le polygone en rajoutant le premier sommet à la fin
    ferme = np.vstack([contour, contour[0]])
    ax.plot(ferme[:, 0], ferme[:, 1], label=nom, color=couleur, **style)
