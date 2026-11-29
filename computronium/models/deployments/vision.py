"""
TileNet Vision: Convolutional TileNet for Image Processing
===========================================================

Extends TileNet with convolutional capabilities for vision tasks:
- ConvTileNet: Convolutional tile architecture
- Vision-specific tile configurations
- Image augmentation support
- Vision benchmarks (MNIST, CIFAR-10, ImageNet)

The configuration and feature extractor now inherit from the unified
``DeploymentConfig`` hierarchy in ``deployments/base``; this module only
adds the vision-specific pieces (augmentation, the registered model).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

import torch
from torch import nn

from computronium.core.model import BioModel
from computronium.models.deployments import _feature_extractors as _fe
from computronium.models.deployments.base import (
    ConvDeploymentConfig,
    build_tile_head,
)
from computronium.models.deployments.config import ModelConfig

# Re-export the (now shared) feature extractor under its historical name.
ConvFeatureExtractor = _fe.ConvFeatureExtractor

__all__ = [
    "ConvFeatureExtractor",
    "ConvTileNet",
    "ConvTileNetConfig",
    "VisionAugmentation",
    "create_cifar_model",
    "create_imagenet_model",
    "create_mnist_model",
    "create_vision_model",
]
if TYPE_CHECKING:
    from torch import Tensor


# =============================================================================
# Configuration
# =============================================================================


@dataclass(frozen=True, slots=True)
class ConvTileNetConfig(ConvDeploymentConfig):
    """Configuration for Convolutional TileNet.

    Inherits the shared deployment fields from ``ConvDeploymentConfig`` and
    keeps the same defaults the historical ``ConvTileNetConfig`` exposed.
    """

    # Historical vision default learning rate differs from the generic base.
    learning_rate: float = 0.01


# =============================================================================
# Convolutional TileNet
# =============================================================================


class ConvTileNet(BioModel):
    """Convolutional TileNet for vision tasks.

    Combines convolutional feature extraction with TileNet's
    tile-based local learning for the classification head.

    Parameters
    ----------
    config : ConvTileNetConfig, optional
        Configuration
    **kwargs
        Additional configuration parameters

    Examples
    --------
    >>> config = ConvTileNetConfig(
    ...     input_channels=3,
    ...     input_size=32,
    ...     num_classes=10,
    ... )
    >>> model = ConvTileNet(config)
    >>> for images, labels in dataloader:
    ...     stats = model.train_step(images, labels)
    """

    algorithm_name = "ConvTileNet"

    def __init__(
        self,
        config: ConvTileNetConfig | None = None,
        **kwargs: Any,
    ) -> None:
        if config is None:
            config = ConvTileNetConfig(**kwargs)

        super().__init__(
            ModelConfig(  # type: ignore[arg-type]
                name="conv_tile",
                input_dim=config.input_channels * config.input_size * config.input_size,
                output_dim=config.num_classes,
            )
        )

        self.config = config
        self.input_format = "spatial"  # Signal to CoreTrainer to preserve spatial input

        # Convolutional feature extractor (shared implementation)
        self.feature_extractor = ConvFeatureExtractor(config)  # type: ignore[arg-type]

        # TileNet classification head
        self._build_tile_head(config)

        # Regularization
        self._dropout = (
            nn.Dropout(config.dropout) if config.dropout > 0 else nn.Identity()
        )

        # State tracking
        self._step_count = 0

    def _build_tile_head(self, config: ConvTileNetConfig) -> None:
        """Build the tile-substrate classification head."""
        feature_dim = self.feature_extractor.output_size
        self.head = build_tile_head(config, feature_dim, config.num_classes)

    def extract_features(self, x: Tensor) -> Tensor:
        """Extract convolutional features."""
        return self.feature_extractor(x)

    def train_step(self, x: Tensor, y: Tensor) -> dict[str, float]:
        """Perform one training step.

        Parameters
        ----------
        x : torch.Tensor
            Input images (batch, channels, height, width)
        y : torch.Tensor
            Target labels

        Returns
        -------
        dict
            Training statistics
        """
        self._step_count += 1

        features = self.extract_features(x)
        features = self._dropout(features)

        return self.head.local_update(features.detach(), y)

    def forward(
        self,
        x: Tensor,
        return_features: bool = False,
    ) -> Tensor | tuple[Tensor, Tensor]:
        """Forward pass.

        Parameters
        ----------
        x : torch.Tensor
            Input images
        return_features : bool
            If True, return features as well

        Returns
        -------
        torch.Tensor or tuple
            Logits, or (logits, features)
        """
        features = self.extract_features(x)
        logits = self.head(features)

        if return_features:
            return logits, features
        return logits


# =============================================================================
# Vision Data Augmentation
# =============================================================================


class VisionAugmentation:
    """Vision data augmentation utilities."""

    def __init__(
        self,
        random_crop: bool = False,
        crop_size: int | None = None,
        random_flip: bool = False,
        color_jitter: bool = False,
        normalize: bool = True,
        mean: tuple[float, ...] = (0.485, 0.456, 0.406),
        std: tuple[float, ...] = (0.229, 0.224, 0.225),
    ) -> None:
        self.random_crop = random_crop
        self.crop_size = crop_size
        self.random_flip = random_flip
        self.color_jitter = color_jitter
        self.normalize = normalize
        self.mean = torch.tensor(mean).view(1, 3, 1, 1)
        self.std = torch.tensor(std).view(1, 3, 1, 1)

    def __call__(self, x: Tensor, y: Tensor | None = None) -> Tensor:
        """Apply augmentation."""
        if self.random_crop and self.crop_size:
            x = self._random_crop(x)

        if self.random_flip:
            x = self._random_flip(x)

        if self.color_jitter:
            x = self._color_jitter(x)

        if self.normalize:
            x = (x - self.mean.to(x.device)) / self.std.to(x.device)

        return x

    def _random_crop(self, x: Tensor) -> Tensor:
        """Random crop."""
        if self.crop_size is None:
            return x
        _b, _c, h, w = x.shape
        top = torch.randint(0, h - self.crop_size + 1, (1,)).item()
        left = torch.randint(0, w - self.crop_size + 1, (1,)).item()
        return x[:, :, top : top + self.crop_size, left : left + self.crop_size]

    def _random_flip(self, x: Tensor) -> Tensor:
        """Random horizontal flip."""
        if torch.rand(1) > 0.5:
            return x.flip(-1)
        return x

    def _color_jitter(self, x: Tensor) -> Tensor:
        """Simple color jitter."""
        brightness = torch.empty(1).uniform_(0.8, 1.2).item()
        x = x * brightness  # ruff: ignore[non-augmented-assignment]

        contrast = torch.empty(1).uniform_(0.8, 1.2).item()
        x = x * contrast  # ruff: ignore[non-augmented-assignment]

        return x


# =============================================================================
# Factory Functions
# =============================================================================


def create_vision_model(
    input_channels: int = 3,
    input_size: int = 32,
    num_classes: int = 10,
    conv_channels: list[int] | None = None,
    neurons_per_tile: int = 64,
    mode: Literal["pc", "ep"] = "pc",
    algorithm: Literal["ep", "fa", "tp", "pc", "hebbian", "snn"] = "ep",
    **kwargs: Any,
) -> ConvTileNet:
    """Create a ConvTileNet model for vision tasks."""
    config = ConvTileNetConfig(
        input_channels=input_channels,
        input_size=input_size,
        num_classes=num_classes,
        conv_channels=conv_channels or [32, 64, 128],
        neurons_per_tile=neurons_per_tile,
        mode=mode,
        algorithm=algorithm,
        **kwargs,
    )
    return ConvTileNet(config)


def create_mnist_model(
    neurons_per_tile: int = 64,
    **kwargs: Any,
) -> ConvTileNet:
    """Create ConvTileNet for MNIST."""
    return create_vision_model(
        input_channels=1,
        input_size=28,
        num_classes=10,
        conv_channels=[16, 32, 64],
        neurons_per_tile=neurons_per_tile,
        **kwargs,
    )


def create_cifar_model(
    neurons_per_tile: int = 128,
    **kwargs: Any,
) -> ConvTileNet:
    """Create ConvTileNet for CIFAR-10/100."""
    return create_vision_model(
        input_channels=3,
        input_size=32,
        num_classes=10,  # or 100 for CIFAR-100
        conv_channels=[64, 128, 256],
        neurons_per_tile=neurons_per_tile,
        use_pooling=True,
        **kwargs,
    )


def create_imagenet_model(
    neurons_per_tile: int = 256,
    num_classes: int = 1000,
    **kwargs: Any,
) -> ConvTileNet:
    """Create ConvTileNet for ImageNet."""
    conv_channels = [64, 128, 256, 512]
    return create_vision_model(
        input_channels=3,
        input_size=224,
        num_classes=num_classes,
        conv_channels=conv_channels,
        kernel_sizes=[3] * len(conv_channels),
        neurons_per_tile=neurons_per_tile,
        use_pooling=True,
        **kwargs,
    )
