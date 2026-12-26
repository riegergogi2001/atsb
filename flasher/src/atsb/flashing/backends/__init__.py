"""The USB protocols the program speaks. A new one is a file in this folder and its name in this line."""
from .sdx_hid import SdxHidBackend

BACKENDS = (SdxHidBackend,)
