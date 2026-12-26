"""
Task factory for the merged task hierarchy.

All concrete task classes now live in ``domains/``.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import torch
from torch import nn
from torch.utils.data import Dataset

if TYPE_CHECKING:
    from torch.utils.data import DataLoader

from computronium.core.logging import get_logger
from computronium.domains.analog import MemristorSimulationTask
from computronium.domains.base import (
    DomainSpec,
    DomainTask,
    DomainType,
    Metrics,
    TaskSplit,
)
from computronium.domains.neuromorphic import DVSGesturesTask, SpikingMNISTTask
from computronium.domains.photonic import OpticalMNISTSimTask
from computronium.domains.quantum import QuantumCircuitLearningTask
from computronium.domains.timeseries import TimeSeriesTask
from computronium.domains.trainer import _TaskTrainer

__all__ = [
    "CharNGramTask",
    "CopyTask",
    "DVSGesturesTask",
    "GraphClassificationTask",
    "MemristorSimulationTask",
    "OpticalMNISTSimTask",
    "QuantumCircuitLearningTask",
    "SequentialMNISTTask",
    "SpikingMNISTTask",
    "TimeSeriesTask",
    "create_task",
    "logger",
]

logger = get_logger()


class SequentialMNISTTask(DomainTask):
    """Sequential MNIST: MNIST pixels fed as a sequence (1x784).

    This exercises recurrent, causal_transformer, NTM, and NCA geometries
    which require sequential input processing.
    """

    def __init__(
        self,
        name: str = "sequential_mnist",
        device: str = "cpu",
        quick_mode: bool = False,
        data_dir: str = "./data",
        download: bool = True,
        num_workers: int = 0,
        **kwargs,
    ):
        super().__init__(name, device=device, quick_mode=quick_mode, **kwargs)
        self.data_dir = data_dir
        self.download = download
        self.num_workers = num_workers
        self._input_dim = 784  # 28*28 flattened sequence
        self._output_dim = 10

    @property
    def domain_type(self) -> DomainType:
        return DomainType.VISION

    @property
    def spec(self) -> DomainSpec:
        return DomainSpec(
            name=self.name,
            domain_type=DomainType.VISION,
            description="Sequential MNIST: pixels fed as 784-step sequence",
            default_metrics=["accuracy", "loss"],
            supported_tasks=["classification"],
            default_batch_size=64,
            default_lr=1e-3,
            requires_sequence=True,
            tags=["vision", "sequential", "mnist"],
        )

    def setup(self) -> None:
        from torch.utils.data import DataLoader, TensorDataset
        from torchvision import datasets

        transform = None  # We'll flatten manually
        train_ds = datasets.MNIST(
            self.data_dir,
            train=True,
            download=self.download,
            transform=transform,
        )
        val_ds = datasets.MNIST(
            self.data_dir,
            train=False,
            download=self.download,
            transform=transform,
        )

        # Flatten images to sequences: [B, 1, 28, 28] -> [B, 784]
        train_x = train_ds.data.float() / 255.0
        train_x = train_x.view(train_x.size(0), -1)  # [B, 784]
        train_y = train_ds.targets

        val_x = val_ds.data.float() / 255.0
        val_x = val_x.view(val_x.size(0), -1)
        val_y = val_ds.targets

        train_ds = TensorDataset(train_x, train_y)
        val_ds = TensorDataset(val_x, val_y)

        self._train_loader = DataLoader(
            train_ds,
            batch_size=32 if self.quick_mode else 64,
            shuffle=True,
            num_workers=self.num_workers,
        )
        self._val_loader = DataLoader(
            val_ds,
            batch_size=32 if self.quick_mode else 64,
            shuffle=False,
            num_workers=self.num_workers,
        )
        self._test_loader = self._val_loader
        self._setup_done = True

    def get_dataloader(self, split: TaskSplit) -> DataLoader:
        if not self._setup_done:
            self.setup()
        if split == TaskSplit.TRAIN:
            assert self._train_loader is not None
            return self._train_loader
        assert self._val_loader is not None
        return self._val_loader

    def evaluate(
        self,
        model: nn.Module,
        split: TaskSplit = TaskSplit.VAL,
        max_batches: int | None = None,
    ) -> Metrics:
        was_training = model.training
        model.eval()
        try:
            loader = self.get_dataloader(split)
            total_loss = 0.0
            total_correct = 0
            total_samples = 0
            with torch.no_grad():
                for i, (batch_inputs, batch_targets) in enumerate(loader):
                    if max_batches and i >= max_batches:
                        break
                    dev_inputs = batch_inputs.to(self.device)
                    dev_targets = batch_targets.to(self.device)
                    outputs = model(dev_inputs)
                    loss = self.compute_loss(outputs, dev_targets)
                    total_loss += loss.item() * dev_inputs.size(0)
                    total_correct += (outputs.argmax(1) == dev_targets).sum().item()
                    total_samples += dev_inputs.size(0)
            avg_loss = total_loss / total_samples if total_samples > 0 else 0.0
            accuracy = total_correct / total_samples if total_samples > 0 else 0.0
        finally:
            if was_training:
                model.train()
        return Metrics(loss=avg_loss, accuracy=accuracy)


class CopyTask(DomainTask):
    """Copy task: Model must predict the next token in a sequence after a delimiter.

    This exercises attention, recurrent, and NTM geometries which require
    memory and sequence processing. The task is framed as next-token prediction:
    given the input sequence + delimiter + prefix of copied sequence, predict
    the next token in the copied sequence.
    """

    def __init__(
        self,
        name: str = "copy_task",
        device: str = "cpu",
        quick_mode: bool = False,
        seq_len: int = 10,
        vocab_size: int = 8,
        num_workers: int = 0,
        **kwargs,
    ):
        super().__init__(name, device=device, quick_mode=quick_mode, **kwargs)
        self.seq_len = seq_len
        self.vocab_size = vocab_size
        self.num_workers = num_workers
        self._batch_size = 32 if quick_mode else 64
        # Input: padded to max_len = 2*seq_len + 1 (original seq + delimiter + max copied prefix)
        # Output: vocab_size (next token prediction)
        self._input_dim = 2 * seq_len + 1
        self._output_dim = vocab_size

    @property
    def domain_type(self) -> DomainType:
        return DomainType.MEMORY

    @property
    def spec(self) -> DomainSpec:
        return DomainSpec(
            name=self.name,
            domain_type=DomainType.MEMORY,
            description="Copy task: next-token prediction after delimiter",
            default_metrics=["accuracy", "loss"],
            supported_tasks=["sequence_copy"],
            default_batch_size=64,
            default_lr=1e-3,
            requires_sequence=True,
            tags=["timeseries", "memory", "copy"],
        )

    def setup(self) -> None:
        import torch
        from torch.utils.data import DataLoader, TensorDataset

        # Generate synthetic copy task data
        n_train = 1000 if self.quick_mode else 10000
        n_val = 200 if self.quick_mode else 2000

        # Input sequences: random tokens from vocab
        train_seq = torch.randint(0, self.vocab_size, (n_train, self.seq_len))
        val_seq = torch.randint(0, self.vocab_size, (n_val, self.seq_len))

        # Delimiter token (vocab_size)
        delimiter = torch.full((n_train, 1), self.vocab_size, dtype=torch.long)
        val_delimiter = torch.full((n_val, 1), self.vocab_size, dtype=torch.long)

        # Create next-token prediction samples
        # For each sequence, create samples: (prefix + delimiter + copied_prefix) -> next_token
        # We'll generate all positions in the copy phase

        # For simplicity, use fixed-length input by padding
        # Max input length: seq_len (original) + 1 (delimiter) + seq_len (max copied prefix) = 2*seq_len + 1
        max_len = 2 * self.seq_len + 1
        pad_token = self.vocab_size + 1  # Use a different token for padding

        def create_padded_samples(seqs, delims):
            samples_x = []
            samples_y = []
            for seq, delim in zip(seqs, delims):
                context = torch.cat([seq, delim])  # [seq_len + 1]
                for t in range(self.seq_len):
                    prefix = seq[:t] if t > 0 else torch.empty(0, dtype=torch.long)
                    x = torch.cat([context, prefix])  # [seq_len + 1 + t]
                    # Pad to max_len
                    if len(x) < max_len:
                        x = torch.cat([
                            x,
                            torch.full(
                                (max_len - len(x),), pad_token, dtype=torch.long
                            ),
                        ])
                    samples_x.append(x)
                    samples_y.append(seq[t])
            return torch.stack(samples_x).float(), torch.stack(samples_y)

        train_x, train_y = create_padded_samples(train_seq, delimiter)
        val_x, val_y = create_padded_samples(val_seq, val_delimiter)

        train_ds = TensorDataset(train_x, train_y)
        val_ds = TensorDataset(val_x, val_y)

        self._train_loader = DataLoader(
            train_ds,
            batch_size=self._batch_size,
            shuffle=True,
            num_workers=self.num_workers,
        )
        self._val_loader = DataLoader(
            val_ds,
            batch_size=self._batch_size,
            shuffle=False,
            num_workers=self.num_workers,
        )
        self._test_loader = self._val_loader
        self._setup_done = True

    def get_dataloader(self, split: TaskSplit) -> DataLoader:
        if not self._setup_done:
            self.setup()
        if split == TaskSplit.TRAIN:
            assert self._train_loader is not None
            return self._train_loader
        assert self._val_loader is not None
        return self._val_loader

    def evaluate(
        self,
        model: nn.Module,
        split: TaskSplit = TaskSplit.VAL,
        max_batches: int | None = None,
    ) -> Metrics:
        was_training = model.training
        model.eval()
        try:
            loader = self.get_dataloader(split)
            total_loss = 0.0
            total_correct = 0
            total_samples = 0
            with torch.no_grad():
                for i, (batch_inputs, batch_targets) in enumerate(loader):
                    if max_batches and i >= max_batches:
                        break
                    dev_inputs = batch_inputs.to(self.device)
                    dev_targets = batch_targets.to(self.device)
                    outputs = model(dev_inputs)
                    loss = self.compute_loss(outputs, dev_targets)
                    total_loss += loss.item() * dev_inputs.size(0)
                    total_correct += (outputs.argmax(1) == dev_targets).sum().item()
                    total_samples += dev_inputs.size(0)
            avg_loss = total_loss / total_samples if total_samples > 0 else 0.0
            accuracy = total_correct / total_samples if total_samples > 0 else 0.0
        finally:
            if was_training:
                model.train()
        return Metrics(loss=avg_loss, accuracy=accuracy)

    def compute_loss(
        self, outputs: torch.Tensor, targets: torch.Tensor
    ) -> torch.Tensor:
        # Handle padded inputs: mask out padding tokens in loss
        # For now, use standard cross_entropy (padding tokens will have random targets)
        # A proper implementation would mask the loss
        return torch.nn.functional.cross_entropy(outputs, targets)


_GRAPH_SPLIT_SEED = 0
_GRAPH_TRAIN_FRACTION = 0.8

# One TU dataset per graph-classification task name. The held-out split is a
# dataset property, so the dataset also fixes measurement resolution: MUTAG's
# 38 evaluation graphs are 0.026 per graph (majority baseline 0.658), which is
# why a ">0.70" MUTAG claim cannot be told apart from noise. PROTEINS (1113
# graphs, 60/40 class balance) holds out 223 graphs — 0.00448 per graph.
GRAPH_CLASSIFICATION_DATASETS: dict[str, str] = {
    "graph_classification": "MUTAG",
    "proteins": "PROTEINS",
}


def _stratified_split(
    labels: torch.Tensor, *, seed: int = _GRAPH_SPLIT_SEED
) -> tuple[torch.Tensor, torch.Tensor]:
    """Deterministic, label-stratified train/val indices.

    Args:
        labels: One label per example.
        seed: Split seed, fixed so every run evaluates the same held-out set.

    Returns:
        Train and validation index tensors.
    """
    generator = torch.Generator().manual_seed(seed)
    train_parts: list[torch.Tensor] = []
    val_parts: list[torch.Tensor] = []
    for label in labels.unique():
        idx = (labels == label).nonzero().flatten()
        idx = idx[torch.randperm(idx.numel(), generator=generator)]
        n_train = round(_GRAPH_TRAIN_FRACTION * idx.numel())
        train_parts.append(idx[:n_train])
        val_parts.append(idx[n_train:])
    return torch.cat(train_parts), torch.cat(val_parts)


class GraphClassificationTask(DomainTask):
    """Graph classification: classify entire graphs, not nodes.

    Backed by a TU dataset named in :data:`GRAPH_CLASSIFICATION_DATASETS`.
    This exercises the graph and spatial_lattice geometries.
    """

    def __init__(
        self,
        name: str = "graph_classification",
        device: str = "cpu",
        quick_mode: bool = False,
        dataset_name: str = GRAPH_CLASSIFICATION_DATASETS["graph_classification"],
        num_workers: int = 0,
        **kwargs,
    ):
        super().__init__(name, device=device, quick_mode=quick_mode, **kwargs)
        self.dataset_name = dataset_name
        self.num_workers = num_workers
        self._input_dim = None  # Will be set in setup
        self._output_dim = None

    @property
    def domain_type(self) -> DomainType:
        return DomainType.GRAPH

    @property
    def spec(self) -> DomainSpec:
        return DomainSpec(
            name=self.name,
            domain_type=DomainType.GRAPH,
            description="Graph classification: classify entire graphs",
            default_metrics=["accuracy", "loss"],
            supported_tasks=["graph_classification"],
            default_batch_size=32,
            default_lr=1e-2,
            tags=["graph", "classification", "tu"],
        )

    def setup(self) -> None:
        try:
            from torch_geometric.datasets import TUDataset
            from torch_geometric.loader import DataLoader as GeoDataLoader
        except ImportError:
            raise ImportError(
                "torch-geometric required for graph classification. "
                "Install with: pip install torch-geometric"
            )

        dataset = TUDataset(root="./data", name=self.dataset_name)
        self._input_dim = dataset.num_features
        self._output_dim = dataset.num_classes

        # The split is a dataset property, not a training seed: a seed plan
        # varies initialization and batch order, so an unseeded randperm would
        # give every seed a different held-out set and make seeds incomparable.
        labels = torch.cat([data.y.view(-1) for data in dataset])
        train_idx, val_idx = _stratified_split(labels)

        train_ds = dataset[train_idx]
        val_ds = dataset[val_idx]

        self._train_loader = GeoDataLoader(
            train_ds,  # type: ignore[arg-type]
            batch_size=32 if self.quick_mode else 64,
            shuffle=True,
            num_workers=self.num_workers,
        )
        self._val_loader = GeoDataLoader(
            val_ds,  # type: ignore[arg-type]
            batch_size=32 if self.quick_mode else 64,
            shuffle=False,
            num_workers=self.num_workers,
        )
        self._test_loader = self._val_loader
        self._setup_done = True

    def get_dataloader(self, split: TaskSplit) -> DataLoader:
        if not self._setup_done:
            self.setup()
        if split == TaskSplit.TRAIN:
            assert self._train_loader is not None
            return self._train_loader
        assert self._val_loader is not None
        return self._val_loader

    def evaluate(
        self,
        model: nn.Module,
        split: TaskSplit = TaskSplit.VAL,
        max_batches: int | None = None,
    ) -> Metrics:
        was_training = model.training
        model.eval()
        labels: list[torch.Tensor] = []
        majority_baseline = 0.0
        try:
            # For graph classification, we need to handle batch differently
            loader = self.get_dataloader(split)
            total_loss = 0.0
            total_correct = 0
            total_samples = 0
            with torch.no_grad():
                for i, data_batch in enumerate(loader):
                    if max_batches and i >= max_batches:
                        break
                    dev_batch = data_batch.to(self.device)
                    outputs = model(dev_batch.x, dev_batch.edge_index, dev_batch.batch)
                    loss = self.compute_loss(outputs, dev_batch.y)
                    total_loss += loss.item() * dev_batch.num_graphs
                    total_correct += (outputs.argmax(1) == dev_batch.y).sum().item()
                    total_samples += dev_batch.num_graphs
                    labels.append(dev_batch.y.detach().cpu().view(-1))
            avg_loss = total_loss / total_samples if total_samples > 0 else 0.0
            accuracy = total_correct / total_samples if total_samples > 0 else 0.0
            # R1: the held-out graph split is small enough that val_acc alone is
            # unreadable — report the majority-class rate beside it, so a cell
            # below it is visibly below chance rather than "close to 0.70".
            if labels:
                y_all = torch.cat(labels)
                if y_all.numel():
                    majority_baseline = y_all.bincount().max().item() / y_all.numel()
        finally:
            if was_training:
                model.train()
        return Metrics(
            loss=avg_loss,
            accuracy=accuracy,
            custom={
                "majority_baseline": majority_baseline,
                "val_acc_over_majority": accuracy - majority_baseline,
            },
        )


class _NextCharDataset(Dataset):
    """Deterministic next-character items over a cyclic pattern.

    Item ``i`` is the context window starting at ``starts[i]`` and its target
    is the following character. Starts are drawn once with a fixed seed, so a
    validation pass measures the same items on every run — the dummy
    single-sample loader this replaces reported 0.0 accuracy by construction.
    """

    def __init__(self, vocab_size: int, context_len: int, size: int, seed: int) -> None:
        self.vocab_size = vocab_size
        self.context_len = context_len
        generator = torch.Generator().manual_seed(seed)
        self.starts = torch.randint(
            0, vocab_size - context_len, (size,), generator=generator
        )

    def __len__(self) -> int:
        return len(self.starts)

    def __getitem__(self, index: int) -> tuple[torch.Tensor, torch.Tensor]:
        start = int(self.starts[index])
        seq = torch.arange(start, start + self.context_len + 1) % self.vocab_size
        return seq[:-1].float(), seq[-1].long()


class CharNGramTask(DomainTask):
    """Synthetic task: Predict next character from previous N chars.

    Dataset: Deterministic repeating patterns or simple probabilistic grammar.
    Input: [B, SeqLen] (indices)
    Output: [B, VocabSize] (logits for last char)
    """

    def __init__(
        self,
        name: str = "char_ngram",
        device: str = "cpu",
        quick_mode: bool = False,
        vocab_size: int = 27,
        context_len: int = 3,
        **kwargs,
    ):
        super().__init__(name, device=device, quick_mode=quick_mode, **kwargs)
        self.vocab_size = vocab_size
        self.context_len = context_len
        self._input_dim = context_len
        self._output_dim = vocab_size
        self.pattern = torch.arange(vocab_size)

    @property
    def domain_type(self) -> DomainType:
        return DomainType.LM

    @property
    def spec(self) -> DomainSpec:
        return DomainSpec(
            name=self.name,
            domain_type=DomainType.LM,
            description="Character n-gram language modeling",
            default_metrics=["loss", "perplexity"],
            supported_tasks=["language_modeling"],
            default_batch_size=32,
            default_lr=1e-3,
            requires_sequence=True,
            tags=["lm", "character", "ngram"],
        )

    def setup(self) -> None:
        from torch.utils.data import DataLoader

        if self._train_loader is None:
            self._train_loader = DataLoader(
                _NextCharDataset(self.vocab_size, self.context_len, 4096, seed=0),
                batch_size=self.batch_size,
            )
            self._val_loader = DataLoader(
                _NextCharDataset(self.vocab_size, self.context_len, 1024, seed=1),
                batch_size=self.batch_size,
            )
            self._test_loader = self._val_loader
        self._setup_done = True

    def get_dataloader(self, split: TaskSplit) -> DataLoader:
        if not self._setup_done:
            self.setup()
        if split == TaskSplit.TRAIN:
            assert self._train_loader is not None
            return self._train_loader
        assert self._val_loader is not None
        return self._val_loader

    def get_batch(
        self, split: str | TaskSplit = "train", batch_size: int = 32
    ) -> tuple[torch.Tensor, torch.Tensor]:
        starts = torch.randint(0, self.vocab_size - self.context_len, (batch_size,))
        x_list: list[torch.Tensor] = []
        y_list: list[torch.Tensor] = []
        for s in starts:
            seq = (
                torch.arange(s.item(), s.item() + self.context_len + 1)
                % self.vocab_size
            )
            x_list.append(seq[:-1])
            y_list.append(seq[-1])
        x = torch.stack(x_list).to(self.device).float().unsqueeze(2)
        x = x.view(x.size(0), -1)
        y = torch.stack(y_list).to(self.device).long()
        return x, y

    def compute_loss(
        self, outputs: torch.Tensor, targets: torch.Tensor
    ) -> torch.Tensor:
        return torch.nn.functional.cross_entropy(outputs, targets)

    def evaluate(
        self,
        model: nn.Module,
        split: TaskSplit = TaskSplit.VAL,
        max_batches: int | None = None,
    ) -> Metrics:
        was_training = model.training
        model.eval()
        try:
            loader = self.get_dataloader(split)
            total_loss = 0.0
            total_correct = 0
            total_samples = 0
            with torch.no_grad():
                for i, (batch_inputs, batch_targets) in enumerate(loader):
                    if max_batches and i >= max_batches:
                        break
                    dev_inputs = batch_inputs.to(self.device)
                    dev_targets = batch_targets.to(self.device)
                    outputs = model(dev_inputs)
                    loss = self.compute_loss(outputs, dev_targets)
                    total_loss += loss.item() * dev_inputs.size(0)
                    total_correct += (outputs.argmax(1) == dev_targets).sum().item()
                    total_samples += dev_inputs.size(0)
            avg_loss = total_loss / total_samples if total_samples > 0 else 0.0
            accuracy = total_correct / total_samples if total_samples > 0 else 0.0
        finally:
            if was_training:
                model.train()
        return Metrics(
            loss=avg_loss,
            accuracy=accuracy,
            perplexity=math.exp(min(avg_loss, 10)),
        )

    def create_trainer(self, model: nn.Module, **kwargs) -> _TaskTrainer:
        kwargs.pop("device", None)
        return _TaskTrainer(model, self, device=str(self.device), **kwargs)

    def compute_metrics(
        self, logits: torch.Tensor, y: torch.Tensor, loss: float
    ) -> dict[str, float]:
        return {"loss": loss}


def _parse_split_digits(task_name: str) -> tuple[list[int] | None, str]:
    """Parse 'mnist_01' into ([0, 1], 'mnist'). Returns (None, task_name) if no digits."""
    if "_" not in task_name or not any(c.isdigit() for c in task_name):
        return None, task_name

    parts = task_name.split("_")
    digits: list[int] = []
    clean_name_parts: list[str] = []
    for p in parts:
        if p.isdigit():
            for d in p:
                digits.append(int(d))
        elif p == "split":
            continue
        else:
            clean_name_parts.append(p)

    if not digits:
        return None, task_name

    included_classes = sorted(set(digits))
    base_name = "_".join(clean_name_parts)
    if "mnist" in task_name and "mnist" not in base_name:
        base_name = "mnist"
    elif "cifar" in task_name and "cifar" not in base_name:
        base_name = "cifar10"

    return included_classes, base_name


def _normalize_vision_name(base_name: str) -> str:  # ruff: ignore[too-many-return-statements]
    """Normalize a vision dataset name to the canonical key."""
    match base_name:
        case n if "kmnist" in n or "kuzushiji" in n:
            return "kmnist"
        case n if "cifar" in n:
            return "cifar100" if "100" in n else "cifar10"
        case n if "fashion" in n:
            return "fashion_mnist"
        case n if "digits" in n:
            return "digits"
        case n if "usps" in n:
            return "usps"
        case n if "svhn" in n:
            return "svhn"
        case n if "mnist" in n:
            return "mnist"
        case _:
            return base_name


def create_task(  # ruff: ignore[too-many-return-statements, complex-structure, too-many-branches]
    task_name: str, device: str = "cpu", quick_mode: bool = False, **kwargs
) -> DomainTask:
    """Factory function for tasks. Maps string names to Task classes via heuristics.

    ``quick_mode=True`` defaults DataLoader ``num_workers`` to 0 (forkserver
    race mitigation, D7 precedent) unless overridden via kwargs.
    """
    if quick_mode and "num_workers" not in kwargs:
        kwargs["num_workers"] = 0
    match task_name:
        case "char_ngram":
            return CharNGramTask(name=task_name, device=device, quick_mode=quick_mode)
        case "pendulum":
            from computronium.domains.rl import RLTask

            return RLTask(
                name=task_name, env_id="Pendulum-v1", device=str(device), **kwargs
            )
        case "acrobot":
            from computronium.domains.rl import RLTask

            return RLTask(
                name=task_name, env_id="Acrobot-v1", device=str(device), **kwargs
            )
        case "cartpole" | "rl":
            from computronium.domains.rl import RLTask

            return RLTask(
                name=task_name, env_id="CartPole-v1", device=str(device), **kwargs
            )
        case "shakespeare" | "tiny_shakespeare":
            from computronium.domains.lm import LMTask

            return LMTask(
                name=task_name,
                dataset_name="tiny_shakespeare",
                device=str(device),
                **kwargs,
            )
        case "xor" | "spiral" | "circles":
            from computronium.domains.vision import VisionTask

            return VisionTask(
                name=task_name,
                dataset_name=task_name,
                device=str(device),
                **kwargs,
            )
        case "sequential_mnist":
            return SequentialMNISTTask(
                name=task_name, device=str(device), quick_mode=quick_mode, **kwargs
            )
        case "spiking_mnist":
            return SpikingMNISTTask(
                name=task_name, device=str(device), quick_mode=quick_mode, **kwargs
            )
        case "dvs_gestures":
            return DVSGesturesTask(
                name=task_name, device=str(device), quick_mode=quick_mode, **kwargs
            )
        case "optical_mnist_sim":
            return OpticalMNISTSimTask(
                name=task_name, device=str(device), quick_mode=quick_mode, **kwargs
            )
        case "quantum_circuit_learning":
            return QuantumCircuitLearningTask(
                name=task_name, device=str(device), quick_mode=quick_mode, **kwargs
            )
        case "memristor_simulation":
            return MemristorSimulationTask(
                name=task_name, device=str(device), quick_mode=quick_mode, **kwargs
            )
        case "split_mnist":
            from computronium.domains.vision import (
                CONTINUAL_DEFAULT_TASK_ID,
                SplitMNIST,
            )

            # A registry task must be creatable from its id alone (TODO104 A14):
            # a bare continual id means its declared first split.
            kwargs.setdefault("task_id", CONTINUAL_DEFAULT_TASK_ID)
            return SplitMNIST(
                name=task_name, device=str(device), quick_mode=quick_mode, **kwargs
            )
        case "permuted_mnist":
            from computronium.domains.vision import PermutedMNIST

            kwargs.setdefault("task_id", 0)
            return PermutedMNIST(
                name=task_name, device=str(device), quick_mode=quick_mode, **kwargs
            )
        case "copy_task":
            return CopyTask(
                name=task_name, device=str(device), quick_mode=quick_mode, **kwargs
            )
        case "synthetic_forecast":
            from computronium.domains.timeseries import TimeSeriesTask

            return TimeSeriesTask(
                name=task_name,
                dataset_name="synthetic",
                device=str(device),
                quick_mode=quick_mode,
                **kwargs,
            )
        case "delayed_cue":
            from computronium.domains.sequence import SequenceTask

            return SequenceTask(
                name=task_name,
                device=str(device),
                quick_mode=quick_mode,
                **kwargs,
            )
        case "pendulum_state" | "lorenz_state":
            from computronium.domains.scientific import ScientificTask

            return ScientificTask(
                name=task_name,
                dataset_name=task_name.removesuffix("_state"),
                device=str(device),
                **kwargs,
            )
        case "graph_classification" | "proteins":
            return GraphClassificationTask(
                name=task_name,
                dataset_name=GRAPH_CLASSIFICATION_DATASETS[task_name],
                device=str(device),
                quick_mode=quick_mode,
                **kwargs,
            )
        case _:
            _included_classes, base_name = _parse_split_digits(task_name)

    VISION_KEYWORDS = {"vision", "mnist", "cifar", "fashion", "usps", "svhn", "digits"}

    if any(kw in base_name for kw in VISION_KEYWORDS):
        from computronium.domains.vision import VisionTask

        name = _normalize_vision_name(base_name)
        return VisionTask(
            name=name,
            dataset_name=name,
            device=str(device),
            **kwargs,
        )

    match base_name:
        case "cora" | "pubmed" | "citeseer":
            from computronium.domains.graph import GraphTask

            return GraphTask(
                name=base_name, dataset_name=base_name, device=str(device), **kwargs
            )
        case "breast_cancer" | "california_housing" | "diabetes" | "iris" | "wine":
            from computronium.domains.tabular import TabularTask

            return TabularTask(
                name=base_name, dataset_name=base_name, device=str(device), **kwargs
            )
        case _:
            raise ValueError(
                f"Unknown task '{task_name}': no resolution path; "
                "available names are in domains.registry.SUPPORTED_TASKS "
                "(no silent fallback to the LM lane)"
            )
