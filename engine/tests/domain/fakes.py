"""In-memory stand-in for the Adjudicator port. Knows only what each test tells it."""
from engine.domain.model import Accepted, Board, IssueCode, Rejected


class FakeAdjudicator:
    def __init__(self, board: Board, provinces=(), accepts=None, rejects=None, legal=None):
        self._board = board
        self._provinces = set(provinces)
        self._accepts = accepts or {}      # power -> {canonical text: normalised text}
        self._rejects = rejects or {}      # power -> {canonical text: (IssueCode, reason)}
        self._legal = legal or {}          # power -> {province: [orders]}
        self.validated = []                # (power, text) the domain asked about

    def provinces(self):
        return self._provinces

    def board(self):
        return self._board

    def validate(self, power, order_text):
        self.validated.append((power, order_text))
        if order_text in self._accepts.get(power, {}):
            return Accepted(self._accepts[power][order_text])
        code, reason = self._rejects.get(power, {}).get(order_text, (IssueCode.NOT_ADJACENT, "rejected by fake"))
        return Rejected(code, reason)

    def legal_orders(self, power):
        return self._legal.get(power, {})
