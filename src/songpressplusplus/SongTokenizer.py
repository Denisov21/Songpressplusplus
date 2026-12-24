###############################################################
# Name:             SongTokenizer.py
# Purpose:     Subclass of Tokenizer to tokenize songs
# Author:         Luca Allulli (webmaster@roma21.it)
# Modified by:  Denisov21
# Created:     2009-01-31
# Copyright: Luca Allulli (https://www.skeed.it/songpress)
#               Modifications copyright Denisov21
# License:     GNU GPL v2
###############################################################

        
import re

from .Tokenizer import *


class SongTokenizer(Tokenizer):
    def __init__(self, l):
        Tokenizer.__init__(self, l)
        # Posizione del commento a fianco dei comandi, None se non c'e'
        self._comment_pos = self.InlineCommentPos(l)

    # Commento a fianco di uno o piu' comandi: {time:4/4} #commento
    # Prima del '#' possono esserci solo comandi {...} e spazi: cosi' i diesis
    # negli accordi ([DO#]), nei comandi ({key:FA#}) e i '#' nel testo restano
    # come sono.
    _inline_re = re.compile(r'(?:[ \t]*\{[^{}]*\})+(?=[ \t]*#)')

    @classmethod
    def InlineCommentPos(cls, l):
        """Indice in cui inizia il commento a fianco dei comandi (spazi prima
        del '#' compresi), oppure None se la riga non ne ha."""
        m = cls._inline_re.match(l)
        return m.end() if m else None

    @classmethod
    def StripInlineComment(cls, l):
        """La riga senza il commento a fianco dei comandi."""
        p = cls.InlineCommentPos(l)
        return l if p is None else l[:p]

    def __next__(self):
        if (self._comment_pos is not None and not self.repeatToken
                and self.pos == self._comment_pos):
            # Da qui a fine riga (a capo escluso) e' tutto commento
            end = self.pos + len(self.line[self.pos:].rstrip('\r\n'))
            tok = Token(self.commentToken, self.pos, end, self.line[self.pos:end])
            self._comment_pos = None
            self.pos = end
            self.prevToken = tok
            return tok
        return Tokenizer.__next__(self)

    #Tokens
    openCurlyToken = TokenType(r'(\{)', 'openCurlyToken')
    closeCurlyToken = TokenType(r'(\})', 'closeCurlyToken')
    commentToken = TokenType('^([ \t]*#.*)$', 'commentToken')
    normalToken = TokenType('([^[{]+)', 'normalToken')
    commandToken = TokenType('([^}:]+)', 'commandToken')
    attrToken = TokenType('([^}]+)', 'attrToken')
    # [[testo]]: testo tra parentesi quadre, non e' un accordo
    literalToken = TokenType(r'(\[\[[^\[\]]*\]\])', 'literalToken')
    chordToken = TokenType(r'(\[[^]]*)', 'chordToken')
    closeChordToken = TokenType(r'(\])', 'closeChordToken')
    colonToken = TokenType('(:)', 'colonToken')

    #States
    normal = 1
    command = 2
    attr = 3
    
    #Transition function
    transition = {
        normal: (
            (openCurlyToken, command),
            (literalToken, normal),
            (chordToken, normal),
            (closeChordToken, normal),
            (commentToken, normal),
            (normalToken, normal),
        ),
        command: (
            (colonToken, attr),
            (closeCurlyToken, normal),
            (commandToken, command),
        ),
        attr: (
            (attrToken, attr),
            (closeCurlyToken, normal),
        )
    }

