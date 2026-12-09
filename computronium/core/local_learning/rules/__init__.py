"""Learning-rule optimizer implementations.

Each rule implements the :class:`LearningRuleOptimizer` protocol
(:class:`~computronium.core.local_learning.rules.base.LearningRuleOptimizer`)
with a ``step(x, target)`` method that drives forward/backward/propagation.

Moved from ``zoo/propagators/`` as the canonical home for learning rules.
"""

# Import all rules to trigger @register_credit_assignment registration
from . import backprop, base, eqprop, fa, hebbian, spiking

__all__ = [
    "backprop",
    "base",
    "eqprop",
    "fa",
    "hebbian",
    "spiking",
]
