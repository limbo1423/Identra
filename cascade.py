"""Cascade: pieces of 3–5 cells, with gravity and chain reactions after a clear."""
from random import Random

WIDTH, HEIGHT = 9, 16
SHAPES = (
    ("###",),
    ("##", "#."),
    ("#.#", "###"),
    (".#.", "###", ".#."),
    ("##.", ".##"),
    ("##", "##"),
    ("###", ".#."),
    ("##.", ".#.", ".##"),
    ("#...", "####"),
)


def coordinates(shape):
    return tuple((x,y) for y,row in enumerate(SHAPES[shape]) for x,c in enumerate(row) if c=="#")


def rotate(cells, clockwise=True):
    points = [(-y,x) if clockwise else (y,-x) for x,y in cells]
    left, top = min(x for x,y in points), min(y for x,y in points)
    return tuple((x-left,y-top) for x,y in points)


def empty_row():
    return [None]*WIDTH


class Cascade:
    flash_time = .22

    def __init__(self, rng=None):
        self.rng = rng or Random()
        self.board = [empty_row() for _ in range(HEIGHT)]
        self.queue = []
        self.held = None
        self.used_hold = self.over = False
        self.lines = self.score = self.chain = self.bonus = 0
        self.clearing = []
        self.flash = self.banner = 0.
        self.spawn()

    @property
    def level(self):
        return 1+self.lines//6

    @property
    def period(self):
        return max(.08, .78*.85**(self.level-1))

    def spawn(self,shape=None):
        if len(self.queue)<4:
            bag = list(range(len(SHAPES)))
            self.rng.shuffle(bag)
            self.queue.extend(bag)
        self.shape = self.queue.pop(0) if shape is None else shape
        self.cells = coordinates(self.shape)
        self.x = (WIDTH-1-max(x for x,y in self.cells))//2
        self.y = 0
        self.elapsed = self.grounded = 0.
        self.resets = 0
        self.over = not self.fits()

    def fits(self,dx=0,dy=0,cells=None):
        for x,y in cells or self.cells:
            col,row = self.x+x+dx,self.y+y+dy
            if not (0<=col<WIDTH and 0<=row<HEIGHT) or self.board[row][col] is not None:
                return False
        return True

    @property
    def active(self):
        return not self.over and not self.clearing

    def landing(self):
        offset = 0
        while self.fits(dy=offset+1):
            offset += 1
        return self.y+offset

    def adjust(self,dx,dy,cells):
        if not self.active or not self.fits(dx,dy,cells):
            return False
        if not self.fits(dy=1) and self.resets<8:
            self.grounded = 0.
            self.resets += 1
        self.x += dx
        self.y += dy
        self.cells = cells
        return True

    def slide(self,direction):
        return self.adjust(direction,0,self.cells)

    def turn(self,clockwise=True):
        cells = rotate(self.cells,clockwise)
        # Centre the new bounding box, then try nearby offsets at walls and ledges.
        dx = int((max(x for x,y in self.cells)-max(x for x,y in cells))/2)
        dy = int((max(y for x,y in self.cells)-max(y for x,y in cells))/2)
        for x,y in ((0,0),(-1,0),(1,0),(0,1),(0,-1),(-2,0),(2,0),(0,2),(0,-2)):
            if self.adjust(dx+x,dy+y,cells):
                return True
        return self.adjust(0,0,cells)

    def hold(self):
        if self.active and not self.used_hold:
            swap,self.held = self.held,self.shape
            self.used_hold = True
            self.spawn(swap)

    def drop(self):
        if self.active:
            end = self.landing()
            self.score += (end-self.y)*2
            self.y = end
            self.lock()

    def lock(self):
        for x,y in self.cells:
            self.board[self.y+y][self.x+x] = self.shape
        self.used_hold = False
        self.chain = 0
        self.check_rows()

    def check_rows(self):
        self.clearing = [i for i,row in enumerate(self.board) if None not in row]
        if self.clearing:
            self.flash = self.flash_time
            self.chain += 1
            self.bonus = 100*len(self.clearing)**2*self.level*self.chain
            self.score += self.bonus
            self.lines += len(self.clearing)
            self.banner = 1.1
        else:
            self.spawn()

    def collapse(self):
        # Each column settles independently, so cavities can trigger further clears.
        for x in range(WIDTH):
            stack = [row[x] for y,row in enumerate(self.board)
                     if y not in self.clearing and row[x] is not None]
            for y,v in enumerate([None]*(HEIGHT-len(stack))+stack):
                self.board[y][x] = v
        self.check_rows()

    def advance(self,seconds,soft=False):
        if self.over:
            return
        self.banner = max(0., self.banner-seconds)
        if self.clearing:
            self.flash -= seconds
            if self.flash<=0:
                self.collapse()
            return
        if not self.fits(dy=1):
            self.grounded += seconds
            if self.grounded>=.38:
                self.lock()
            return
        self.elapsed += seconds
        delay = min(.042,self.period) if soft else self.period
        if self.elapsed>=delay:
            self.elapsed = 0.
            self.y += 1
            if soft:
                self.score += 1

