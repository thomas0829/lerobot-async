#!/usr/bin/env python

# Copyright 2024 The HuggingFace Inc. team. All rights reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Configuration class for DiT (Diffusion Transformer) Policy."""

from dataclasses import dataclass, field

from lerobot.configs.policies import PreTrainedConfig
from lerobot.configs.types import NormalizationMode
from lerobot.optim.optimizers import AdamConfig
from lerobot.optim.schedulers import DiffuserSchedulerConfig


@PreTrainedConfig.register_subclass("dit")
@dataclass
class DiTConfig(PreTrainedConfig):
    """Configuration class for DiT (Diffusion Transformer) Policy.

    This configuration extends the base DiffusionPolicy to support DiT-specific parameters
    including vision-language encoders, VAE, and transformer architecture parameters.

    Args:
        n_obs_steps: Number of environment steps worth of observations to pass to the policy.
        horizon: Diffusion model action prediction size.
        n_action_steps: The number of action steps to run in the environment for one invocation.
        action_dof: Degrees of freedom for actions (e.g., 7 for SO100: 6 joints + 1 gripper).
        
        # Image encoder configuration
        image_encoder_model_name: Name of the CLIP vision model (e.g., "ViT-B-32").
        image_encoder_pretrained: Pretrained weights source (e.g., "openai").
        image_feature_dim: Dimension of image features after encoding.
        freeze_image_encoder: Whether to freeze the image encoder during training.
        normalize_image_features: Whether to normalize image features.
        crop_ratio: Ratio for center/random cropping of images.
        crop_is_random: Whether to use random cropping (vs center crop).
        image_feature_aggregation: How to aggregate image features ("cls+patch", "cls", "patch").
        
        # Text encoder configuration (for language-conditioned policies)
        text_encoder_model_name: Name of the CLIP text model.
        text_encoder_pretrained: Pretrained weights source for text encoder.
        text_feature_dim: Dimension of text features after encoding.
        freeze_text_encoder: Whether to freeze the text encoder during training.
        normalize_text_features: Whether to normalize text features.
        text_feature_aggregation: How to aggregate text features ("tokens", "cls").
        
        # VAE configuration (for latent diffusion)
        vae_ckpt_path: Path to pretrained VAE checkpoint.
        vae_in_channels: Number of input channels for VAE.
        vae_latent_size: Spatial size of VAE latent space.
        vae_latent_dim: Dimension of VAE latent space.
        
        # DiT architecture
        patch_size: Patch size for DiT transformer.
        embed_dim: Embedding dimension for DiT.
        num_heads: Number of attention heads in DiT.
        depth: Number of transformer blocks in DiT.
        mlp_ratio: Ratio of MLP hidden dim to embedding dim.
        
        # Training configuration
        training_objective: Training objective ("flow_matching", "ddpm", etc.).
        denoising_model_type: Type of denoising model ("ditx", "dit", "unet").
        use_language: Whether to use language conditioning.
        use_vae: Whether to use VAE for latent diffusion.
        
        # Original diffusion parameters (inherited)
        pretrained_backbone_weights: Pretrained weights for vision backbone (if not using CLIP).
        use_group_norm: Whether to use group normalization.
        spatial_softmax_num_keypoints: Number of keypoints for SpatialSoftmax.
        use_separate_rgb_encoder_per_camera: Whether to use separate encoders per camera.
        down_dims: Feature dimensions for U-Net downsampling stages.
        kernel_size: Convolutional kernel size.
        n_groups: Number of groups for group norm.
        diffusion_step_embed_dim: Embedding dimension for diffusion timestep.
        use_film_scale_modulation: Whether to use FiLM scale modulation.
        noise_scheduler_type: Type of noise scheduler ("DDPM", "DDIM").
        num_train_timesteps: Number of training timesteps.
        beta_schedule: Beta schedule type.
        beta_start: Starting beta value.
        beta_end: Ending beta value.
        prediction_type: Type of prediction ("epsilon", "sample").
        clip_sample: Whether to clip samples.
        clip_sample_range: Range for clipping samples.
        num_inference_steps: Number of inference steps.
        do_mask_loss_for_padding: Whether to mask loss for padding.
    """

    # Inputs / output structure
    n_obs_steps: int = 2
    horizon: int = 16
    n_action_steps: int = 8
    action_dof: int = 7  # For SO100: 6 joints + 1 gripper

    normalization_mapping: dict[str, NormalizationMode] = field(
        default_factory=lambda: {
            "VISUAL": NormalizationMode.MEAN_STD,
            "STATE": NormalizationMode.MIN_MAX,
            "ACTION": NormalizationMode.MIN_MAX,
        }
    )

    # Drop last frames to avoid excessive padding
    drop_n_last_frames: int = 7  # horizon - n_action_steps - n_obs_steps + 1

    # Image encoder configuration (CLIP-based)
    image_encoder_model_name: str = "ViT-B-32"
    image_encoder_pretrained: str = "openai"
    image_feature_dim: int = 512
    freeze_image_encoder: bool = True
    normalize_image_features: bool = True
    crop_ratio: float = 0.95
    crop_shape: tuple[int, int] | None = None  # For compatibility with DiffusionPolicy
    crop_is_random: bool = True
    image_feature_aggregation: str = "cls+patch"  # Options: "cls", "patch", "cls+patch"

    # Legacy vision backbone (for backward compatibility with non-CLIP models)
    vision_backbone: str = "resnet18"  # Fallback for DiffusionPolicy compatibility
    pretrained_backbone_weights: str | None = None
    use_group_norm: bool = True
    spatial_softmax_num_keypoints: int = 32
    use_separate_rgb_encoder_per_camera: bool = False

    # Text encoder configuration (for language conditioning)
    text_encoder_model_name: str = "ViT-B-32"
    text_encoder_pretrained: str = "openai"
    text_feature_dim: int = 512
    freeze_text_encoder: bool = True
    normalize_text_features: bool = True
    text_feature_aggregation: str = "tokens"  # Options: "tokens", "cls"

    # VAE configuration (for latent diffusion)
    vae_ckpt_path: str | None = None
    vae_in_channels: int = 32
    vae_latent_size: int = 1
    vae_latent_dim: int = 512

    # DiT transformer architecture
    patch_size: int = 16
    embed_dim: int = 768
    num_heads: int = 8
    depth: int = 12
    mlp_ratio: float = 4.0

    # Training configuration
    training_objective: str = "flow_matching"  # Options: "flow_matching", "ddpm"
    denoising_model_type: str = "ditx"  # Options: "ditx", "dit", "unet"
    use_language: bool = True
    use_vae: bool = False

    # U-Net parameters (for when denoising_model_type == "unet")
    down_dims: tuple[int, ...] = (512, 1024, 2048)
    kernel_size: int = 5
    n_groups: int = 8
    diffusion_step_embed_dim: int = 128
    use_film_scale_modulation: bool = True

    # Noise scheduler configuration
    noise_scheduler_type: str = "DDPM"
    num_train_timesteps: int = 100
    beta_schedule: str = "squaredcos_cap_v2"
    beta_start: float = 0.0001
    beta_end: float = 0.02
    prediction_type: str = "epsilon"
    clip_sample: bool = True
    clip_sample_range: float = 1.0

    # Inference
    num_inference_steps: int | None = None

    # Loss computation
    do_mask_loss_for_padding: bool = False

    # Pretrained model path (for loading checkpoints)
    pretrained_path: str | None = None

    # Training presets
    optimizer_lr: float = 1e-4
    optimizer_betas: tuple[float, float] = (0.95, 0.999)
    optimizer_eps: float = 1e-8
    optimizer_weight_decay: float = 1e-6
    scheduler_name: str = "cosine"
    scheduler_warmup_steps: int = 500

    def __post_init__(self):
        super().__post_init__()

        """Input validation."""
        # Validate denoising model type
        supported_denoising_models = ["ditx", "dit", "unet"]
        if self.denoising_model_type not in supported_denoising_models:
            raise ValueError(
                f"`denoising_model_type` must be one of {supported_denoising_models}. "
                f"Got {self.denoising_model_type}."
            )

        # Validate training objective
        supported_objectives = ["flow_matching", "ddpm", "epsilon", "sample"]
        if self.training_objective not in supported_objectives:
            raise ValueError(
                f"`training_objective` must be one of {supported_objectives}. "
                f"Got {self.training_objective}."
            )

        # Validate prediction type
        supported_prediction_types = ["epsilon", "sample"]
        if self.prediction_type not in supported_prediction_types:
            raise ValueError(
                f"`prediction_type` must be one of {supported_prediction_types}. "
                f"Got {self.prediction_type}."
            )

        # Validate noise scheduler
        supported_noise_schedulers = ["DDPM", "DDIM"]
        if self.noise_scheduler_type not in supported_noise_schedulers:
            raise ValueError(
                f"`noise_scheduler_type` must be one of {supported_noise_schedulers}. "
                f"Got {self.noise_scheduler_type}."
            )

        # Validate image feature aggregation
        supported_aggregations = ["cls", "patch", "cls+patch"]
        if self.image_feature_aggregation not in supported_aggregations:
            raise ValueError(
                f"`image_feature_aggregation` must be one of {supported_aggregations}. "
                f"Got {self.image_feature_aggregation}."
            )

        # Check horizon compatibility with U-Net downsampling (only for U-Net model)
        if self.denoising_model_type == "unet":
            downsampling_factor = 2 ** len(self.down_dims)
            if self.horizon % downsampling_factor != 0:
                raise ValueError(
                    f"When using U-Net, horizon should be divisible by {downsampling_factor} "
                    f"(2^{len(self.down_dims)}). Got {self.horizon=} and {self.down_dims=}"
                )

        # Validate VAE configuration
        if self.use_vae and self.vae_ckpt_path is None:
            raise ValueError("When `use_vae=True`, `vae_ckpt_path` must be provided.")

    def get_optimizer_preset(self) -> AdamConfig:
        return AdamConfig(
            lr=self.optimizer_lr,
            betas=self.optimizer_betas,
            eps=self.optimizer_eps,
            weight_decay=self.optimizer_weight_decay,
        )

    def get_scheduler_preset(self) -> DiffuserSchedulerConfig:
        return DiffuserSchedulerConfig(
            name=self.scheduler_name,
            num_warmup_steps=self.scheduler_warmup_steps,
        )

    def validate_features(self) -> None:
        """Validate input/output features."""
        if len(self.image_features) == 0 and self.env_state_feature is None:
            raise ValueError("You must provide at least one image or the environment state among the inputs.")

        # Validate crop ratio
        if self.crop_ratio is not None:
            for key, image_ft in self.image_features.items():
                crop_h = int(image_ft.shape[1] * self.crop_ratio)
                crop_w = int(image_ft.shape[2] * self.crop_ratio)
                if crop_h <= 0 or crop_w <= 0:
                    raise ValueError(
                        f"`crop_ratio` should result in positive crop dimensions. "
                        f"Got {self.crop_ratio} for `crop_ratio` and {image_ft.shape} for `{key}`."
                    )

        # Check that all input images have the same shape
        if len(self.image_features) > 0:
            first_image_key, first_image_ft = next(iter(self.image_features.items()))
            for key, image_ft in self.image_features.items():
                if image_ft.shape != first_image_ft.shape:
                    raise ValueError(
                        f"`{key}` does not match `{first_image_key}`, but we expect all image shapes to match."
                    )

    @property
    def observation_delta_indices(self) -> list:
        return list(range(1 - self.n_obs_steps, 1))

    @property
    def action_delta_indices(self) -> list:
        return list(range(1 - self.n_obs_steps, 1 - self.n_obs_steps + self.horizon))

    @property
    def reward_delta_indices(self) -> None:
        return None
