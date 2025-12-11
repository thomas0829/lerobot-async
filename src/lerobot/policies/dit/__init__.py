#!/usr/bin/env python

# Copyright 2024 The HuggingFace Inc. team. All rights reserved.

"""DiT Policy package."""

from lerobot.policies.dit.configuration_dit import DiTConfig
from lerobot.policies.dit.modeling_dit import DiTPolicy

__all__ = ["DiTConfig", "DiTPolicy"]
