#!/bin/bash

# Diffusion Policy Training Script
# Dataset: thomas0829/bimanual-so101-stacking-blocks

source /home/duanj1/anaconda3/bin/activate lerobot
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True

# Train Diffusion Policy
python -m lerobot.scripts.train \
    --dataset.repo_id=thomas0829/bimanual_so101_push_and_grab \
    --policy.type=diffusion \
    --output_dir=outputs/train/bimanual-diffusion-push-and-grab \
    --policy.repo_id=thomas0829/policy-bimanual-diffusion-push-and-grab \
    --wandb.enable=true \
    --wandb.project=diffusion-bimanual-push-and-grab \
    --num_workers=4 \
    --batch_size=4 \
    --steps=10000 \
    --eval_freq=2500 \
    --save_freq=2500 \
    --log_freq=100
