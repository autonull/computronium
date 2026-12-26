"""SEC-03 / CAP-03: graph_classification is learnable above a bar above majority."""

from __future__ import annotations

import torch

from computronium.experiment.kernel.compose import compose_cell_system
from computronium.experiment.schema.coordinate import Coordinate
from computronium.measure.systems import ruler_for

MAJORITY = 25 / 38


def test_graph_classification_bar_is_strictly_above_majority() -> None:
    _metric, _direction, bar = ruler_for("graph_classification")
    assert bar is not None
    assert bar > MAJORITY


def test_positive_control_clears_the_graph_bar() -> None:
    from computronium.domains.factory import GraphClassificationTask

    torch.manual_seed(0)
    torch.cuda.manual_seed_all(0)
    _metric, _direction, bar = ruler_for("graph_classification")
    assert bar is not None
    task = GraphClassificationTask("graph_classification", device="cuda")
    task.setup()
    coordinate = Coordinate(
        substrate="digital",
        geometry="graph",
        dynamics="instantaneous",
        plasticity="null",
        credit="gradient",
        update="adafactor",
        params={"update.step_size": 0.05},
    )
    cell = compose_cell_system(
        coordinate=coordinate,
        geometry={"hidden_dim": 64, "num_layers": 2},
        input_shape=(7,),
        output_dim=2,
        task=task,
    )
    system = cell.system.to("cuda")
    train = task.get_dataloader("train")
    for _ in range(10):
        for batch in train:
            system.train_step(
                batch.x.to("cuda"),
                batch.y.to("cuda"),
                edge_index=batch.edge_index.to("cuda"),
                batch=batch.batch.to("cuda"),
            )
    correct = total = 0
    with torch.no_grad():
        for batch in task.get_dataloader("val"):
            logits = system(
                batch.x.to("cuda"),
                batch.edge_index.to("cuda"),
                batch.batch.to("cuda"),
            )
            correct += (logits.argmax(1) == batch.y.to("cuda")).sum().item()
            total += batch.num_graphs
    assert correct / total > bar


def test_label_channel_broadcasts_graph_labels_to_node_rows() -> None:
    from computronium.core.label_channel import LabelChannelSystem, label_augmented

    x = torch.randn(6, 7)
    y = torch.tensor([0, 1, 0])
    batch = torch.tensor([0, 0, 1, 1, 2, 2])
    aug = label_augmented(x, y, 2, batch=batch)
    assert aug.shape == (6, 9)
    expected = torch.tensor([[1, 0], [1, 0], [0, 1], [0, 1], [1, 0], [1, 0]])
    assert torch.equal(aug[:, 7:], expected.float())

    class _Recorder:
        def __init__(self) -> None:
            self.rows: list[torch.Tensor] = []

        def train_step(self, z: torch.Tensor, _y: torch.Tensor, **_: object) -> dict:
            self.rows.append(z.detach().clone())
            return {"loss": 0.0}

        def forward(self, z: torch.Tensor, **_: object) -> torch.Tensor:
            self.rows.append(z.detach().clone())
            assert z.size(0) == 12
            return z[:, 7:9].reshape(2, 3, 2, 2).mean(dim=3).reshape(6, 2)

    inner = _Recorder()
    proxy = LabelChannelSystem(inner, output_dim=2, label_dim=2)
    proxy.train_step(x, y, edge_index=torch.tensor([[0, 1], [1, 2]]), batch=batch)
    assert inner.rows[0].shape == (6, 9)
    scores = proxy.forward(x, edge_index=torch.tensor([[0, 1], [1, 2]]), batch=batch)
    assert scores.shape == (3, 2)
