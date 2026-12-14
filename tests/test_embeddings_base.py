"""Tests for EmbeddingModel and for saving and loading embeddings."""

from pathlib import Path

import numpy as np
import pytest

from snomedkit.embeddings import EmbeddingModel, load_embeddings, save_embeddings


class LengthModel(EmbeddingModel):
    """Returns plain lists, as some models do."""

    def get_embedding(self, word):
        return [len(word), 1.0]


class PathModel(LengthModel):
    def load_model(self, model_path):
        return f"loaded {model_path}"

    def train_model(self, corpora):
        return f"trained {corpora}"


def test_only_get_embedding_is_needed() -> None:
    model = LengthModel()
    assert model.model is None
    assert model.get_embeddings(["a", "bbb"]) == [[1, 1.0], [3, 1.0]]
    for call in (model.train_model, model.save_model, model.load_model):
        with pytest.raises(NotImplementedError, match="LengthModel"):
            call("x")
    with pytest.raises(TypeError):
        EmbeddingModel()


def test_embedding_from_list() -> None:
    model = LengthModel()
    assert model.get_embedding_from_list(["a", "bbb"]).tolist() == [2, 1]
    assert model.get_embedding_from_list(["a", "bbb"], agg_average=False).tolist() == [4, 2]
    with pytest.raises(ValueError, match="at least one text"):
        model.get_embedding_from_list([])


def test_constructor_loads_or_trains() -> None:
    assert PathModel("file").model == "loaded file"
    assert PathModel(corpora=["a"]).model == "trained ['a']"
    with pytest.warns(UserWarning, match="corpora is ignored"):
        assert PathModel("file", ["a"]).model == "loaded file"


@pytest.mark.parametrize("ids", [[22298006, 900000000000441003], ["22298006_0", "22298006_1"]])
def test_save_and_load(tmp_path: Path, ids: list) -> None:
    path = tmp_path / "embeddings.npz"
    save_embeddings({ids[0]: [1.0, 2.0], ids[1]: np.array([3.0, 4.0])}, path)
    loaded = load_embeddings(path)
    assert list(loaded) == ids
    assert type(next(iter(loaded))) is type(ids[0])
    assert loaded[ids[1]].tolist() == [3, 4]


def test_save_rejects_mixed_ids(tmp_path: Path) -> None:
    with pytest.raises(TypeError, match="all int or all str"):
        save_embeddings({1: [1.0], "2": [2.0]}, tmp_path / "x.npz")


def test_load_never_runs_code(tmp_path: Path) -> None:
    path = tmp_path / "unsafe.npz"
    np.savez(path, ids=np.array([object()], dtype=object), vectors=np.zeros((1, 2)))
    with pytest.raises(ValueError, match="allow_pickle"):
        load_embeddings(path)
