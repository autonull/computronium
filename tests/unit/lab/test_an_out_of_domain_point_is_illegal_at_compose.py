"""Lock I9: an out-of-domain sparsity point is illegal at compose, not a
``runtime_error`` inside training.

Measured 2026-12-08 on the digits matrix (``sweep126.sqlite3``): the
``sparse`` ladder points at ``substrate.sparsity`` 5.0 and 50.0 composed,
trained, and failed with "GradientCredit: no gradient reached target
indices" — recorded ``status=error, cause=runtime_error``. The declared
domain is (0.0, 0.99) (``SPARSITY_DOMAIN``, read by ``hyperparameters()``);
every point
outside it, from any path, is refused by ``SystemConfig.validate`` as a
``StructuralVoidError``, which the compose probe and the cell both read as
``illegal``. The ladder clamp (D19's other half) keeps new ladders inside;
this lock covers a box that names the point directly.
"""

from __future__ import annotations

import pytest

from computronium.core.exceptions import StructuralVoidError
from computronium.experiment.kernel.evaluate import EvaluationError, TaskShape
from computronium.lab.space import Box
from computronium.ontology.credit import CreditAssignmentConfig
from computronium.ontology.dynamics import StateDynamicsConfig
from computronium.ontology.geometry import GeometryConfig
from computronium.ontology.substrate import SubstrateConfig
from computronium.ontology.system import SystemConfig
from computronium.ontology.update import ParameterUpdateConfig
from computronium.state import PlasticityConfig


def _system(sparsity: float) -> SystemConfig:
    return SystemConfig(
        substrate=SubstrateConfig.sparse(sparsity=sparsity),
        geometry=GeometryConfig.feedforward(
            input_dim=784, output_dim=10, hidden_dims=(128,)
        ),
        dynamics=StateDynamicsConfig.instantaneous(),
        plasticity=PlasticityConfig.null(),
        credit=CreditAssignmentConfig.gradient(),
        update=ParameterUpdateConfig.euclidean(),
    )


@pytest.mark.parametrize("sparsity", [5.0, 50.0, -0.5, 1.0])
def test_an_out_of_domain_sparsity_is_refused_at_validate(sparsity: float) -> None:
    with pytest.raises(StructuralVoidError, match="sparsity") as raised:
        _system(sparsity).validate()

    assert "outside the declared" in str(raised.value)


@pytest.mark.parametrize("sparsity", [0.0, 0.5, 0.99])
def test_an_in_domain_sparsity_validates(sparsity: float) -> None:
    _system(sparsity).validate()


def test_the_refusal_is_illegal_at_compose() -> None:
    """The cell's compose path reads the refusal as ``illegal``, pre-training."""
    from computronium.experiment.kernel import evaluate
    from computronium.experiment.schema.coordinate import Coordinate

    box = Box(substrate="sparse").with_(
        params={"substrate.sparsity": 5.0, "update.step_size": 0.1}
    )
    shape = TaskShape(input_shape=(784,), output_dim=10)

    with pytest.raises(EvaluationError) as raised:
        evaluate._compose_cell(  # pyright: ignore[reportPrivateUsage]
            coordinate=Coordinate(**box.structural(), params=box.params_dict()),
            geometry={},
            shape=shape,
            param_budget=0,
            task=None,
        )

    assert raised.value.cause == "illegal"
    assert "sparsity" in str(raised.value)
