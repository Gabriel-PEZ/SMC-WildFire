import numpy as np
from shapely.geometry import Polygon
from shapely.validation import make_valid


def area_polygon(x):
    return Polygon(x.reshape(-1, 2)).area / 10000 # aire en ha


def iou(a, b):
    A = make_valid(Polygon(a.reshape(-1, 2)))
    B = make_valid(Polygon(b.reshape(-1, 2)))
    return A.intersection(B).area / A.union(B).area # formule IoU


def mean_particle_area(particules, weights=None):
    """Moyenne des aires individuelles des particules, en hectares."""
    return np.average([area_polygon(x) for x in particules], weights=weights)


def mean_perimeter(particules, weights=None):
    """Moyenne des coordonnées des particules, dans la forme d'une particule."""
    return np.average(particules, axis=0, weights=weights)
