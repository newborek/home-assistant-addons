from .rzeczownik import MODULE as rzeczownik
from .serwisownik import MODULE as serwisownik
from .mrozownik import MODULE as mrozownik
from .dokumentator import MODULE as dokumentator
MODULES = {m["slug"]: m for m in (rzeczownik, serwisownik, mrozownik, dokumentator)}
