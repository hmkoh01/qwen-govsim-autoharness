from GO.adapters.ollama_model import OllamaChain, OllamaModelAdapter


def test_select_uses_first_valid_option_not_later_prompt_echo():
    model = OllamaModelAdapter(
        model_name="qwen3:8b",
        endpoint="http://localhost:11434",
        temperature=0,
        timeout_seconds=1,
        model_seed=0,
        think=False,
    )
    chain = OllamaChain("qwen3:8b")
    chain.final_content = "9\nRating (1 to 10): 9"
    result = model.select(
        chain,
        options=[str(i) for i in range(1, 11)],
        default_value="5",
        name="rating",
    )
    assert result["rating"] == "9"
