#!/usr/bin/env python

# Copyright 2024 The HuggingFace Inc. team. All rights reserved.

"""DiT Policy - Diffusion Transformer Policy for robot learning."""

import math
from collections import deque

import torch
import torch.nn as nn
import torch.nn.functional as F
from diffusers.schedulers.scheduling_ddpm import DDPMScheduler
from torch import Tensor

from lerobot.constants import ACTION, OBS_IMAGES, OBS_STATE
from lerobot.policies.dit.configuration_dit import DiTConfig
from lerobot.policies.normalize import Normalize, Unnormalize
from lerobot.policies.pretrained import PreTrainedPolicy
from lerobot.policies.utils import (
    get_device_from_parameters,
    get_dtype_from_parameters,
    populate_queues,
)


try:
    import open_clip
    OPEN_CLIP_AVAILABLE = True
except ImportError:
    OPEN_CLIP_AVAILABLE = False


# ============================================================================
# DiT Architecture Components
# ============================================================================

class LearnedSinusoidalPosEmb(nn.Module):
    """Learnable timestep embedding: sinusoid → MLP.
    
    Used for encoding continuous timesteps in flow matching.
    """
    
    def __init__(self, dim: int, hidden_dim: int | None = None):
        super().__init__()
        self.dim = dim
        self.hidden_dim = hidden_dim or dim * 4
        
    @staticmethod
    def fixed_sinusoidal_embedding(t, dim, max_period=10000):
        """Create fixed sinusoidal embeddings."""
        half = dim // 2
        freqs = torch.exp(
            -math.log(max_period) * torch.arange(start=0, end=half, dtype=torch.float32) / half
        ).to(device=t.device)
        args = t[:, None].float() * freqs[None]
        embedding = torch.cat([torch.cos(args), torch.sin(args)], dim=-1)
        if dim % 2:
            embedding = torch.cat([embedding, torch.zeros_like(embedding[:, :1])], dim=-1)
        return embedding
    
    def forward(self, t):
        """
        Args:
            t: (B,) or (B, 1) timesteps (float, range [0, 1] for flow matching)
        Returns:
            (B, dim) embedded timesteps
        """
        return self.fixed_sinusoidal_embedding(t, self.dim)


class TimestepEmbedder(nn.Module):
    """Embeds scalar timesteps into vector representations.
    
    This is used in the denoising model to project frequency embeddings to hidden_size.
    Simple linear projection: frequency_embedding_size -> hidden_size
    """
    
    def __init__(self, hidden_size: int, frequency_embedding_size: int = 128):
        super().__init__()
        self.frequency_embedding_size = frequency_embedding_size
        # Simple linear projection (no MLP)
        self.mlp = nn.Linear(frequency_embedding_size, hidden_size, bias=True)

    @staticmethod
    def timestep_embedding(t, dim, max_period=10000):
        """Create sinusoidal timestep embeddings."""
        half = dim // 2
        freqs = torch.exp(
            -math.log(max_period) * torch.arange(start=0, end=half, dtype=torch.float32) / half
        ).to(device=t.device)
        args = t[:, None].float() * freqs[None]
        embedding = torch.cat([torch.cos(args), torch.sin(args)], dim=-1)
        if dim % 2:
            embedding = torch.cat([embedding, torch.zeros_like(embedding[:, :1])], dim=-1)
        return embedding

    def forward(self, t):
        t_freq = self.timestep_embedding(t, self.frequency_embedding_size)
        t_emb = self.mlp(t_freq)
        return t_emb


class PositionalEncoding(nn.Module):
    """Learnable positional encoding via MLP."""
    
    def __init__(self, hidden_size: int):
        super().__init__()
        self.mlp = nn.Sequential(
            nn.Linear(hidden_size, hidden_size * 4, bias=True),
            nn.SiLU(),
            nn.Linear(hidden_size * 4, hidden_size, bias=True),
        )
    
    def forward(self, x):
        return self.mlp(x)


class Attention(nn.Module):
    """Multi-head attention."""
    
    def __init__(self, dim: int, num_heads: int = 8):
        super().__init__()
        self.num_heads = num_heads
        self.head_dim = dim // num_heads
        self.scale = self.head_dim ** -0.5
        
        self.q_proj = nn.Linear(dim, dim, bias=True)
        self.kv_proj = nn.Linear(dim, dim * 2, bias=True)
        self.proj = nn.Linear(dim, dim, bias=True)
    
    def forward(self, x, context=None):
        B, N, C = x.shape
        
        q = self.q_proj(x).reshape(B, N, self.num_heads, self.head_dim).transpose(1, 2)
        
        if context is None:
            context = x
        kv = self.kv_proj(context).reshape(B, context.shape[1], 2, self.num_heads, self.head_dim)
        k, v = kv.permute(2, 0, 3, 1, 4)
        
        attn = (q @ k.transpose(-2, -1)) * self.scale
        attn = attn.softmax(dim=-1)
        
        x = (attn @ v).transpose(1, 2).reshape(B, N, C)
        x = self.proj(x)
        return x


class DiTBlock(nn.Module):
    """DiT block with adaptive layer norm and cross-attention."""
    
    def __init__(self, hidden_size: int, num_heads: int, mlp_ratio: float = 4.0):
        super().__init__()
        self.norm1 = nn.LayerNorm(hidden_size, elementwise_affine=False, eps=1e-6)
        self.attn1 = Attention(hidden_size, num_heads=num_heads)
        self.norm2 = nn.LayerNorm(hidden_size, elementwise_affine=False, eps=1e-6)
        self.attn2 = Attention(hidden_size, num_heads=num_heads)
        self.norm3 = nn.LayerNorm(hidden_size, elementwise_affine=False, eps=1e-6)
        
        mlp_hidden_dim = int(hidden_size * mlp_ratio)
        self.mlp = nn.ModuleDict({
            'fc1': nn.Linear(hidden_size, mlp_hidden_dim, bias=True),
            'fc2': nn.Linear(mlp_hidden_dim, hidden_size, bias=True),
        })
        self.gelu = nn.GELU()
        
        # AdaLN modulation
        self.adaLN_modulation = nn.Sequential(
            nn.SiLU(),
            nn.Linear(hidden_size, 9 * hidden_size, bias=True)
        )
    
    def forward(self, x, c, context=None):
        # c is the conditioning (time embedding + other conditions)
        shift_msa, scale_msa, gate_msa, shift_mca, scale_mca, gate_mca, shift_mlp, scale_mlp, gate_mlp = \
            self.adaLN_modulation(c).chunk(9, dim=-1)
        
        # Self-attention with AdaLN
        x = x + gate_msa * self.attn1(self.norm1(x) * (1 + scale_msa) + shift_msa)
        
        # Cross-attention with AdaLN
        if context is not None:
            x = x + gate_mca * self.attn2(self.norm2(x) * (1 + scale_mca) + shift_mca, context)
        
        # MLP with AdaLN
        mlp_input = self.norm3(x) * (1 + scale_mlp) + shift_mlp
        mlp_output = self.mlp['fc2'](self.gelu(self.mlp['fc1'](mlp_input)))
        x = x + gate_mlp * mlp_output
        
        return x


class FinalLayer(nn.Module):
    """Final layer for DiT."""
    
    def __init__(self, hidden_size: int, out_channels: int):
        super().__init__()
        self.norm_final = nn.LayerNorm(hidden_size, elementwise_affine=False, eps=1e-6)
        self.linear = nn.Linear(hidden_size, out_channels, bias=True)
        self.adaLN_modulation = nn.Sequential(
            nn.SiLU(),
            nn.Linear(hidden_size, 2 * hidden_size, bias=True)
        )
    
    def forward(self, x, c):
        shift, scale = self.adaLN_modulation(c).chunk(2, dim=-1)
        x = self.norm_final(x) * (1 + scale) + shift
        x = self.linear(x)
        return x


class DiTDenoiser(nn.Module):
    """DiT Denoising model."""
    
    def __init__(
        self,
        action_dim: int = 6,
        state_dim: int = 6,
        image_feature_dim: int = 512,
        text_feature_dim: int = 512,
        hidden_size: int = 768,
        depth: int = 12,
        num_heads: int = 8,
        mlp_ratio: float = 4.0,
        use_language: bool = True,
    ):
        super().__init__()
        self.action_dim = action_dim
        self.hidden_size = hidden_size
        self.use_language = use_language
        
        # Input embedders
        self.x_embedder = nn.Linear(action_dim, hidden_size, bias=True)
        self.state_embedder = nn.Linear(state_dim, hidden_size, bias=True)
        self.image_embedder = nn.Linear(image_feature_dim, hidden_size, bias=True)
        if use_language:
            self.text_embedder = nn.Linear(text_feature_dim, hidden_size, bias=True)
        # time_embedder: Linear(128 -> hidden_size) - takes pre-encoded timestep embeddings
        # Sinusoidal encoding is done externally by diffusion_timestep_encoder
        self.time_embedder = nn.Linear(128, hidden_size, bias=True)
        
        # Positional encodings
        self.x_pos_embed = PositionalEncoding(hidden_size)
        self.context_pos_embed = PositionalEncoding(hidden_size)
        
        # Transformer blocks
        self.blocks = nn.ModuleList([
            DiTBlock(hidden_size, num_heads, mlp_ratio=mlp_ratio)
            for _ in range(depth)
        ])
        
        # Final layer
        self.final_layer = FinalLayer(hidden_size, action_dim)
        
        self.initialize_weights()
    
    def initialize_weights(self):
        # Initialize transformer layers
        def _basic_init(module):
            if isinstance(module, nn.Linear):
                torch.nn.init.xavier_uniform_(module.weight)
                if module.bias is not None:
                    nn.init.constant_(module.bias, 0)
        self.apply(_basic_init)
        
        # Zero-out adaLN modulation layers
        for block in self.blocks:
            nn.init.constant_(block.adaLN_modulation[-1].weight, 0)
            nn.init.constant_(block.adaLN_modulation[-1].bias, 0)
        
        # Zero-out final layer
        nn.init.constant_(self.final_layer.adaLN_modulation[-1].weight, 0)
        nn.init.constant_(self.final_layer.adaLN_modulation[-1].bias, 0)
        nn.init.constant_(self.final_layer.linear.weight, 0)
        nn.init.constant_(self.final_layer.linear.bias, 0)
    
    def forward(
        self,
        x: Tensor,
        timestep: Tensor,
        state: Tensor,
        image_features: Tensor,
        text_features: Tensor | None = None,
    ):
        """
        Args:
            x: Noisy action sequence (B, T, action_dim)
            timestep: Sinusoidal timestep embedding (B, 128) - NOT integer timestep!
            state: Robot state (B, n_obs, state_dim)
            image_features: Image features (B, n_obs, n_cameras, image_feature_dim)
            text_features: Text features (B, text_feature_dim), optional
        """
        B = x.shape[0]
        
        # Embed actions
        x = self.x_embedder(x)  # (B, T, hidden_size)
        x = x + self.x_pos_embed(x)
        
        # Embed time (timestep is already 128-dim sinusoidal embedding)
        t_emb = self.time_embedder(timestep)  # Linear(128 -> hidden_size) = (B, hidden_size)
        c = t_emb
        
        # Build context (state + images + text)
        context_list = []
        
        # Add state
        state_emb = self.state_embedder(state)  # (B, n_obs, hidden_size)
        context_list.append(state_emb)
        
        # Add images
        B, n_obs, n_cameras, feat_dim = image_features.shape
        image_features = image_features.reshape(B, n_obs * n_cameras, feat_dim)
        image_emb = self.image_embedder(image_features)  # (B, n_obs*n_cameras, hidden_size)
        context_list.append(image_emb)
        
        # Add text
        if self.use_language and text_features is not None:
            text_emb = self.text_embedder(text_features).unsqueeze(1)  # (B, 1, hidden_size)
            context_list.append(text_emb)
        
        context = torch.cat(context_list, dim=1)  # (B, context_len, hidden_size)
        context = context + self.context_pos_embed(context)
        
        # Apply transformer blocks
        c_expanded = c.unsqueeze(1).expand(-1, x.shape[1], -1)
        for block in self.blocks:
            x = block(x, c_expanded, context)
        
        # Final layer
        x = self.final_layer(x, c_expanded)
        
        return x


# ============================================================================
# CLIP Encoders
# ============================================================================

class CLIPVisionEncoder(nn.Module):
    """CLIP vision encoder wrapper."""
    
    def __init__(
        self,
        model_name: str = "ViT-B-32",
        pretrained: str = "openai",
        freeze: bool = True,
        feature_dim: int = 512,
    ):
        super().__init__()
        if not OPEN_CLIP_AVAILABLE:
            raise ImportError("open_clip is required for CLIP encoder. Install with: pip install open-clip-torch")
        
        # Load CLIP model
        self.visual, _, self.preprocess = open_clip.create_model_and_transforms(model_name, pretrained=pretrained)
        self.visual = self.visual.visual
        
        # Get expected input size from CLIP model (usually 224x224)
        self.input_size = self.visual.image_size if hasattr(self.visual, 'image_size') else (224, 224)
        if isinstance(self.input_size, int):
            self.input_size = (self.input_size, self.input_size)
        
        # Output projection
        self.out = nn.Linear(self.visual.output_dim, feature_dim)
        
        if freeze:
            for param in self.visual.parameters():
                param.requires_grad = False
    
    def forward(self, images: Tensor) -> Tensor:
        """
        Args:
            images: (B, n_obs, n_cameras, C, H, W)
        Returns:
            features: (B, n_obs, n_cameras, feature_dim)
        """
        B, n_obs, n_cameras, C, H, W = images.shape
        images = images.reshape(B * n_obs * n_cameras, C, H, W)
        
        # Resize images to expected CLIP input size if needed
        if H != self.input_size[0] or W != self.input_size[1]:
            images = torch.nn.functional.interpolate(
                images, 
                size=self.input_size, 
                mode='bilinear', 
                align_corners=False
            )
        
        # Extract features
        features = self.visual(images)
        features = self.out(features)
        
        # Reshape back
        features = features.reshape(B, n_obs, n_cameras, -1)
        return features


class CLIPTextEncoder(nn.Module):
    """CLIP text encoder wrapper - only text part, not the full CLIP model."""
    
    def __init__(
        self,
        model_name: str = "ViT-B-32",
        pretrained: str = "openai",
        freeze: bool = True,
        feature_dim: int = 512,
    ):
        super().__init__()
        if not OPEN_CLIP_AVAILABLE:
            raise ImportError("open_clip is required for CLIP encoder")
        
        # Load full CLIP model
        clip_full, _, _ = open_clip.create_model_and_transforms(model_name, pretrained=pretrained)
        # Store it as clip_model to match checkpoint structure
        self.clip_model = clip_full
        
        # Output projection (checkpoint has text_encoder.out.weight/bias)
        self.out = nn.Linear(clip_full.text_projection.shape[0], feature_dim)
        
        if freeze:
            for param in self.clip_model.parameters():
                param.requires_grad = False
    
    def forward(self, text_tokens: Tensor) -> Tensor:
        """Encode text tokens."""
        features = self.clip_model.encode_text(text_tokens)
        return self.out(features)


class DiTDiffusionModel(nn.Module):
    """DiT-based diffusion model with CLIP encoders."""
    
    def __init__(self, config: DiTConfig):
        super().__init__()
        self.config = config
        
        # Vision encoder (CLIP)
        self.rgb_encoder = CLIPVisionEncoder(
            model_name=config.image_encoder_model_name,
            pretrained=config.image_encoder_pretrained,
            freeze=config.freeze_image_encoder,
            feature_dim=config.image_feature_dim,
        )
        
        # Text encoder (CLIP) if using language
        if config.use_language:
            self.text_encoder = CLIPTextEncoder(
                model_name=config.text_encoder_model_name,
                pretrained=config.text_encoder_pretrained,
                freeze=config.freeze_text_encoder,
                feature_dim=config.text_feature_dim,
            )
        
        # Diffusion timestep encoder with MLP structure
        # From checkpoint: mlp.0 is [512, 128], mlp.2 is [128, 512]
        # Structure: 128 -> 512 -> 128
        self.diffusion_timestep_encoder = nn.Sequential(
            nn.Linear(config.diffusion_step_embed_dim, 512, bias=True),
            nn.SiLU(),
            nn.Linear(512, config.diffusion_step_embed_dim, bias=True),
        )
        
        # DiT denoising model
        action_dim = config.action_feature.shape[0]
        state_dim = config.robot_state_feature.shape[0]
        
        self.denoising_model = DiTDenoiser(
            action_dim=action_dim,
            state_dim=state_dim,
            image_feature_dim=config.image_feature_dim,
            text_feature_dim=config.text_feature_dim,
            hidden_size=config.embed_dim,
            depth=config.depth,
            num_heads=config.num_heads,
            mlp_ratio=config.mlp_ratio,
            use_language=config.use_language,
        )
        
        # Noise scheduler
        self.noise_scheduler = DDPMScheduler(
            num_train_timesteps=config.num_train_timesteps,
            beta_start=config.beta_start,
            beta_end=config.beta_end,
            beta_schedule=config.beta_schedule,
            clip_sample=config.clip_sample,
            clip_sample_range=config.clip_sample_range,
            prediction_type=config.prediction_type,
        )
        
        if config.num_inference_steps is None:
            self.num_inference_steps = config.num_train_timesteps
        else:
            self.num_inference_steps = config.num_inference_steps
    
    def encode_images(self, images: Tensor) -> Tensor:
        """Encode images with CLIP."""
        return self.rgb_encoder(images)
    
    def encode_text(self, text_tokens: Tensor) -> Tensor:
        """Encode text with CLIP."""
        if hasattr(self, 'text_encoder'):
            return self.text_encoder(text_tokens)
        return None
    
    @torch.no_grad()
    def generate_actions(self, batch: dict[str, Tensor], deterministic: bool = True) -> Tensor:
        """Generate actions via flow matching ODE integration.
        
        Args:
            batch: Observation batch
            deterministic: If True, use fixed seed for reproducible sampling (safer for robot control)
        """
        device = get_device_from_parameters(self)
        dtype = get_dtype_from_parameters(self)
        
        # Extract observations
        state = batch[OBS_STATE].to(device, dtype=dtype)  # (B, n_obs, state_dim)
        images = batch[OBS_IMAGES].to(device, dtype=dtype)  # (B, n_obs, n_cameras, C, H, W)
        
        B = state.shape[0]
        
        # Encode images
        image_features = self.encode_images(images)  # (B, n_obs, n_cameras, feat_dim)
        
        # Encode text (dummy for now - can be extended later)
        text_features = None
        if self.config.use_language and hasattr(self, 'text_encoder'):
            # Create dummy text features
            text_features = torch.zeros(B, self.config.text_feature_dim, device=device, dtype=dtype)
        
        # Initialize with random noise
        action_dim = self.config.action_feature.shape[0]
        horizon = self.config.horizon
        
        # Use deterministic sampling for safety during robot control
        if deterministic:
            generator = torch.Generator(device=device)
            generator.manual_seed(42)  # Fixed seed for safety
            x = torch.randn(B, horizon, action_dim, device=device, dtype=dtype, generator=generator)
        else:
            x = torch.randn(B, horizon, action_dim, device=device, dtype=dtype)
        
        # Flow matching ODE integration
        # Training uses flow_matching, so inference should use ODE, not DDPM scheduler
        N = self.num_inference_steps
        dt = 1.0 / N
        
        timestep_embedder = LearnedSinusoidalPosEmb(dim=128)
        
        for i in range(N):
            # t goes from 0 to 1 continuously (not discrete timesteps)
            t = torch.full((B,), i / N, device=device, dtype=dtype)
            
            # Encode timestep: t -> sinusoidal embedding (128 dim)
            t_emb = timestep_embedder(t)
            
            # Predict velocity field v (not noise epsilon!)
            v = self.denoising_model(
                x=x,
                timestep=t_emb,  # Pass sinusoidal embedding
                state=state,
                image_features=image_features,
                text_features=text_features,
            )
            
            # ODE integration: x_next = x + dt * v
            x = x + dt * v
        
        # Clip to reasonable range to prevent explosion
        x = torch.clamp(x, -2.0, 2.0)
        
        return x
    
    def compute_loss(self, batch: dict[str, Tensor]) -> Tensor:
        """Compute diffusion training loss."""
        device = get_device_from_parameters(self)
        dtype = get_dtype_from_parameters(self)
        
        # Extract data
        state = batch[OBS_STATE].to(device, dtype=dtype)
        images = batch[OBS_IMAGES].to(device, dtype=dtype)
        actions = batch[ACTION].to(device, dtype=dtype)
        
        B = actions.shape[0]
        
        # Encode images
        image_features = self.encode_images(images)
        
        # Encode text (dummy)
        text_features = None
        if self.config.use_language and hasattr(self, 'text_encoder'):
            text_features = torch.zeros(B, self.config.text_feature_dim, device=device, dtype=dtype)
        
        # Sample noise and timesteps
        noise = torch.randn_like(actions)
        timesteps = torch.randint(
            0, self.noise_scheduler.config.num_train_timesteps, (B,), device=device
        ).long()
        
        # Add noise to actions
        noisy_actions = self.noise_scheduler.add_noise(actions, noise, timesteps)
        
        # Convert timesteps to sinusoidal embeddings
        timestep_emb = TimestepEmbedder.timestep_embedding(timesteps, 128)
        
        # Predict
        pred = self.denoising_model(
            x=noisy_actions,
            timestep=timestep_emb,  # Pass embedding, not integer
            state=state,
            image_features=image_features,
            text_features=text_features,
        )
        
        # Compute loss
        if self.config.prediction_type == "epsilon":
            target = noise
        elif self.config.prediction_type == "sample":
            target = actions
        else:
            raise ValueError(f"Unsupported prediction_type: {self.config.prediction_type}")
        
        loss = torch.nn.functional.mse_loss(pred, target)
        return loss


class DiTPolicy(PreTrainedPolicy):
    """DiT (Diffusion Transformer) Policy."""

    config_class = DiTConfig
    name = "dit"

    def __init__(
        self,
        config: DiTConfig,
        dataset_stats: dict[str, dict[str, Tensor]] | None = None,
    ):
        super().__init__(config)
        config.validate_features()
        self.config = config

        # For DiT models trained externally, we skip automatic normalization
        # and do manual normalization/unnormalization based on known ranges
        self.normalize_inputs = nn.Identity()
        self.normalize_targets = nn.Identity()
        self.unnormalize_outputs = nn.Identity()

        # DiT diffusion model
        self.diffusion = DiTDiffusionModel(config)

        # Queues for action chunking
        self._queues = None
        self.reset()

    def get_optim_params(self):
        return self.diffusion.parameters()

    def reset(self):
        """Clear observation and action queues."""
        self._queues = {
            "observation.state": deque(maxlen=self.config.n_obs_steps),
            "action": deque(maxlen=self.config.n_action_steps),
        }
        if self.config.image_features:
            self._queues["observation.images"] = deque(maxlen=self.config.n_obs_steps)
        if self.config.env_state_feature:
            self._queues["observation.environment_state"] = deque(maxlen=self.config.n_obs_steps)
        
        # Reset safety tracking
        if hasattr(self, '_last_action'):
            delattr(self, '_last_action')

    @torch.no_grad()
    def predict_action_chunk(self, batch: dict[str, Tensor]) -> Tensor:
        """Predict a chunk of actions given environment observations."""
        # Stack n latest observations from the queue
        batch = {k: torch.stack(list(self._queues[k]), dim=1) for k in batch if k in self._queues}
        
        # Generate actions using diffusion model with deterministic sampling for safety
        actions = self.diffusion.generate_actions(batch, deterministic=True)
        
        # Unnormalize outputs
        # If dataset_stats exist, this will do MIN_MAX unnormalization: [-1,1] -> [min,max]
        # If no stats (Identity), we need to manually apply MIN_MAX unnormalization
        actions = self.unnormalize_outputs({ACTION: actions})[ACTION]
        
        # Manual unnormalization for models trained without dataset_stats
        # Model was trained with MIN_MAX normalization: [min, max] -> [-1, 1]
        # Need to reverse: [-1, 1] -> [min, max]
        # Formula: value = (normalized + 1) / 2 * (max - min) + min
        if isinstance(self.unnormalize_outputs, nn.Identity):
            # Manual MIN_MAX unnormalization based on actual dataset statistics
            # Updated for put_the_cube_into_the_cup dataset
            action_min = torch.tensor([-48.78, -99.83, -58.44, 45.27, -7.25, 0.08],
                                     device=actions.device, dtype=actions.dtype)
            action_max = torch.tensor([24.17, 40.58, 99.73, 99.74, 25.67, 30.89],
                                     device=actions.device, dtype=actions.dtype)
            
            # MIN_MAX unnormalization: [-1, 1] -> [min, max]
            actions = (actions + 1.0) / 2.0  # [-1, 1] -> [0, 1]
            actions = actions * (action_max - action_min) + action_min  # [0, 1] -> [min, max]
        
        return actions

    @torch.no_grad()
    def select_action(self, batch: dict[str, Tensor]) -> Tensor:
        """Select a single action given environment observations."""
        # Remove action from batch if present
        if ACTION in batch:
            batch.pop(ACTION)

        batch = dict(batch)
        
        # Manual MIN_MAX normalization for state based on dataset statistics
        # Updated for put_the_cube_into_the_cup dataset
        if OBS_STATE in batch:
            state_min = torch.tensor([-48.69, -99.07, -55.88, 46.27, -7.11, 0.81],
                                    device=batch[OBS_STATE].device, dtype=batch[OBS_STATE].dtype)
            state_max = torch.tensor([23.81, 41.05, 99.19, 98.71, 25.47, 30.33],
                                    device=batch[OBS_STATE].device, dtype=batch[OBS_STATE].dtype)
            # MIN_MAX normalization: [min, max] -> [-1, 1]
            batch[OBS_STATE] = 2.0 * (batch[OBS_STATE] - state_min) / (state_max - state_min) - 1.0
        
        # Manual normalization for images: use stats from preprocessor (ImageNet-like)
        # Images come in as [0, 255] uint8 or [0, 1] float, need to normalize
        image_keys = [k for k in batch.keys() if k.startswith('observation.images.')]
        for key in image_keys:
            img = batch[key]
            # Ensure float in [0, 1]
            if img.dtype == torch.uint8:
                img = img.float() / 255.0
            # Apply normalization from preprocessor: (x - mean) / std
            mean = torch.tensor([0.4850, 0.4560, 0.4060], device=img.device, dtype=img.dtype).view(1, 3, 1, 1)
            std = torch.tensor([0.2290, 0.2240, 0.2250], device=img.device, dtype=img.dtype).view(1, 3, 1, 1)
            batch[key] = (img - mean) / std
        
        # Stack images into single key if present
        if self.config.image_features:
            batch = dict(batch)
            # Dynamically detect which image features are actually present in the batch
            available_image_keys = [key for key in self.config.image_features if key in batch]
            if available_image_keys:
                # Stack cameras: each image is (B, C, H, W) -> (B, n_cameras, C, H, W)
                # After populate_queues and stack in predict_action_chunk: (B, n_obs, n_cameras, C, H, W)
                batch[OBS_IMAGES] = torch.stack([batch[key] for key in available_image_keys], dim=-4)
            else:
                # Fallback: if no config image features found, look for any observation.images.* keys
                image_keys = sorted([k for k in batch.keys() if k.startswith('observation.images.')])
                if image_keys:
                    batch[OBS_IMAGES] = torch.stack([batch[key] for key in image_keys], dim=-4)
        
        # Populate queues
        self._queues = populate_queues(self._queues, batch)

        # If action queue is empty, predict new action chunk
        if len(self._queues[ACTION]) == 0:
            actions = self.predict_action_chunk(batch)
            self._queues[ACTION].extend(actions.transpose(0, 1))

        # Pop next action
        action = self._queues[ACTION].popleft()
        
        # TEMPORARY: Disable velocity limiting to check raw model output
        return action
        
        # SAFETY: Apply velocity limiting to prevent dangerous jumps
        # Get current robot state as reference point
        current_state = batch.get(OBS_STATE, None)
        if current_state is not None:
            reference = current_state.squeeze()
        elif hasattr(self, '_last_action'):
            reference = self._last_action.squeeze()
        else:
            # First action - no limiting, but save for next time
            self._last_action = action.clone()
            return action
        
        # Limit maximum velocity (change per step)
        # For SO100 at 30fps, max_velocity=50 means max speed of 1500 units/sec
        # Reduce this value for safer operation (e.g., 30 for very safe, 50 for moderate)
        max_velocity = 50.0
        action_change = action.squeeze() - reference
        action_change_limited = torch.clamp(action_change, -max_velocity, max_velocity)
        
        # Apply limited change
        action = (reference + action_change_limited).unsqueeze(0)
        self._last_action = action.clone()
        
        return action

    def forward(self, batch: dict[str, Tensor]) -> tuple[Tensor, None]:
        """Run the batch through the model and compute the loss for training or validation."""
        batch = self.normalize_inputs(batch)
        batch = self.normalize_targets(batch)
        
        # Stack images into single key if present
        if self.config.image_features:
            batch[OBS_IMAGES] = torch.stack([batch[key] for key in self.config.image_features], dim=-4)
        
        # Compute loss through diffusion model
        loss = self.diffusion.compute_loss(batch)

        return loss, None
