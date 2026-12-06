"""Shared 24x14 logical display; no GUI or hardware dependencies."""
import json
ROWS, COLS = 14, 24

class Frame:
    def __init__(self):
        self.grid = [[[] for _ in range(COLS)] for _ in range(ROWS)]

    def put(self,row,txt,at=0,size=0,color='g'):
        for n,c in enumerate(str(txt)):
            if at+n>=COLS: break
            if c!=' ': self.grid[row][at+n]=[c if 32<=ord(c)<127 else '?',color,size]

    def pair(self,row,left='',right='',size=0):
        right=str(right)[:COLS]; left=str(left)[:COLS-len(right)]
        self.put(row,left,0,size); self.put(row,right,COLS-len(right),size)

    def center(self,row,txt,size=0,color='g'):
        txt=str(txt)[:COLS]; self.put(row,txt,(COLS-len(txt))//2,size,color)

    def heading(self,txt,pg=''):
        self.grid[0] = [[] for _ in range(COLS)]
        if not pg:
            self.center(0, txt)
            return
        limit = COLS - len(pg) - 1
        txt = txt[:limit]
        self.put(0, txt, (limit - len(txt)) // 2)
        self.put(0, pg, COLS - len(pg), size=1)

    def encode(self):
        return json.dumps({'Target':'Display','Data':[c for row in self.grid for c in row]})
