"""Index existing nominal stations without float parsing, rounding or new geometry."""
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from math import isfinite
import re

from .cross_section_ui import format_chainage

_NUMBER = re.compile(r'^[+-]?\d+(?:\.\d*)?(?:[eE][+-]?\d+)?$')
_KM = re.compile(r'^([+-]?)(\d+)\+(\d{0,3})(?:\.(\d*))?$')
_MAX = Decimal('1.7976931348623157e308')


@dataclass(frozen=True)
class StationQuery:
    value: Decimal | None
    prefix: str
    exact: bool
    bucket: tuple[Decimal, Decimal, bool] | None = None


def parse_station_query(text):
    """Signed absolute km+metres or metres; decimals/exponents are exact input.

    A trailing decimal separator is an unfinished prefix. In km notation the
    sign applies to the whole value. No Decimal arithmetic may round digits.
    """
    text = text.strip().replace('−','-').replace(',','.')
    if len(text)>512:raise ValueError('Wpis jest zbyt długi.')
    if not text:return StationQuery(None,'',False)
    km = _KM.fullmatch(text)
    bucket = None
    if km:
        sign,k,m,fraction = km.groups()
        # Concatenate decimal digits instead of adding under Decimal's context.
        base = str(int(k))
        lo = Decimal(base+'000');hi = Decimal(str(int(k)+1)+'000')
        bucket = lo,hi,sign=='-'
        if not m:return StationQuery(None,'',False,bucket)
        metres = m.zfill(3)
        number = ('-' if sign=='-' else '')+base+metres
        if fraction is not None:number+='.'+fraction
        value = Decimal(number)
        prefix = format(value,'f')
        if fraction=='':prefix+='.' if '.' not in prefix else ''
        return StationQuery(value,prefix,fraction is not None and fraction!='',bucket)
    if not _NUMBER.fullmatch(text):raise ValueError('Wpisz metry lub kilometraż, np. 240, 0+240 albo 0+240,00.')
    try:value=Decimal(text)
    except InvalidOperation as exc:raise ValueError('Nieprawidłowy kilometraż.') from exc
    if not value.is_finite() or value.copy_abs()>_MAX or value.as_tuple().exponent < -400:
        raise ValueError('Kilometraż jest poza zakresem liczbowym aplikacji.')
    prefix = format(value,'f')
    if text.endswith('.') and '.' not in prefix:prefix+='.'
    return StationQuery(value,prefix,'.' in text and not text.endswith('.') or 'e' in text.lower())


@dataclass(frozen=True)
class StationMatches:
    indices: tuple[int, ...]
    automatic: int | None = None
    error: str = ''


class StationIndex:
    """O(n log n) preparation; prefix lookup O(log n + matches), stable row IDs.

    Rounded aliases only discover candidates. Enter alone accepts ONE exact
    numeric match, and never an alias or one of several matching candidates.
    """
    def __init__(self,stations=()):
        self.stations=tuple(stations)
        if any(isinstance(v,bool) or not isfinite(v) for v in self.stations):raise ValueError('Wymagane skończone pikiety.')
        self.values=tuple(Decimal(str(v)) for v in self.stations)
        self.labels=tuple(f'{i+1}. {format_chainage(v)}  |  {v!r} m' for i,v in enumerate(self.stations))
        self.all=tuple(range(len(self.stations)))
        self.exact={};self.aliases={};tokens=[];displays=[]
        for i,(station,value) in enumerate(zip(self.stations,self.values)):
            alias=parse_station_query(format_chainage(station)).value
            displays.append(alias)
            self.exact.setdefault(value,[]).append(i)
            self.aliases.setdefault(alias,[]).append(i)
            tokens.extend(((format(value,'f'),i),(format(alias,'f'),i)))
        tokens.sort()
        self.keys=tuple(t[0] for t in tokens);self.ids=tuple(t[1] for t in tokens)
        self.displays=tuple(displays)
        self.absolute=sorted((v.copy_abs(),i) for i,v in enumerate(self.values))

    def search(self,text):
        try:query=parse_station_query(text)
        except ValueError as exc:return StationMatches((),error=str(exc))
        if not text.strip():return StationMatches(self.all)
        if query.exact:
            found=set(self.exact.get(query.value,()))|set(self.aliases.get(query.value,()))
        elif query.prefix:
            start=bisect_left(self.keys,query.prefix);end=bisect_right(self.keys,query.prefix+'\uffff')
            found=set(self.ids[start:end])
        else:
            lo,hi,negative=query.bucket
            start=bisect_left(self.absolute,(lo,-1));end=bisect_left(self.absolute,(hi,-1))
            found={i for _,i in self.absolute[start:end]}
        if query.bucket:
            lo,hi,negative=query.bucket
            found={i for i in found if any(lo<=v.copy_abs()<hi and (v<0)==negative for v in (self.values[i],self.displays[i]))}
        indices=tuple(sorted(found))
        automatic=indices[0] if len(indices)==1 and self.values[indices[0]]==query.value else None
        return StationMatches(indices,automatic)
