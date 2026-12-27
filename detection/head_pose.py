"""Head angles from MediaPipe's 4x4 face transformation matrix."""
import math


def angles(matrix):
    """Return (pitch, yaw) in degrees. Positive pitch means the head is tipped down."""
    r = matrix
    pitch = math.degrees(math.atan2(r[2][1], r[2][2]))
    yaw = math.degrees(math.atan2(-r[2][0], math.hypot(r[2][1], r[2][2])))
    return pitch, yaw
