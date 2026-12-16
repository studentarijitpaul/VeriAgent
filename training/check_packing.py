"""Verify loss and gradient equivalence with ordinary independent causal sequences."""

import torch
from transformers import Qwen2Config, Qwen2ForCausalLM

from training.fit_v2 import losses
from veriagent.ai.trainer import loss_for


def check():
    torch.manual_seed(9)
    torch.set_num_threads(1)
    model = Qwen2ForCausalLM(
        Qwen2Config(
            vocab_size=32,
            hidden_size=32,
            intermediate_size=64,
            num_hidden_layers=2,
            num_attention_heads=4,
            num_key_value_heads=2,
        )
    ).eval()
    rows = [
        ([1, 2, 3, 4, 5, 6], [-100] * 4 + [5, 6]),
        ([1, 2, 3, 7, 8, 9, 10], [-100] * 4 + [8, 9, 10]),
        ([1, 2, 3, 7, 8, 4], [-100] * 4 + [8, 4]),
    ]
    ordinary = torch.stack([loss_for(model, row) for row in rows])
    ordinary.mean().backward()
    expected = {n: p.grad.clone() for n, p in model.named_parameters()}
    model.zero_grad(set_to_none=True)
    shared = losses(model, rows)
    torch.testing.assert_close(shared, ordinary, atol=1e-5, rtol=1e-5)
    shared.mean().backward()
    for n, p in model.named_parameters():
        torch.testing.assert_close(p.grad, expected[n], atol=1e-5, rtol=1e-5)
    rows[0] = ([1, 2, 3, 14, 15, 16], [-100] * 4 + [15, 16])
    torch.testing.assert_close(losses(model, rows)[1:], shared[1:], atol=1e-6, rtol=1e-6)
    print("Independent and packed losses and gradients match. Branch isolation passed.")


if __name__ == "__main__":
    check()
