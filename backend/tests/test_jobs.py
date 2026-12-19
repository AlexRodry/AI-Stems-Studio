from __future__ import annotations

import copy
import math
import sys
import types
from pathlib import Path

from app.services.jobs import JobManager
from app.settings import Settings


class FakeTensor:
    def __init__(self, data):
        self.data = copy.deepcopy(data)

    @property
    def shape(self) -> tuple[int, ...]:
        def _shape(value) -> tuple[int, ...]:
            if isinstance(value, list):
                if not value:
                    return (0,)
                return (len(value), *_shape(value[0]))
            return ()

        return _shape(self.data)

    def mean(self, dim: int | None = None):
        if dim is None:
            flat = self._flatten(self.data)
            return FakeTensor(sum(flat) / len(flat))
        if dim != 0:
            raise NotImplementedError(f"dim={dim} no soportado en FakeTensor")
        rows = self.data
        columns = zip(*rows)
        return FakeTensor([sum(column) / len(rows) for column in columns])

    def std(self):
        flat = self._flatten(self.data)
        mean_value = sum(flat) / len(flat)
        variance = sum((value - mean_value) ** 2 for value in flat) / len(flat)
        return FakeTensor(math.sqrt(variance))

    def unsqueeze(self, dim: int):
        if dim != 0:
            raise NotImplementedError(f"dim={dim} no soportado en FakeTensor")
        return FakeTensor([self.data])

    def detach(self):
        return self

    def cpu(self):
        return self

    def to_list(self):
        return copy.deepcopy(self.data)

    def _coerce(self, other):
        if isinstance(other, FakeTensor):
            return other.data
        return other

    def _apply(self, value, operand, operation):
        if isinstance(value, list):
            return [self._apply(item, operand, operation) for item in value]
        return operation(value, operand)

    def _flatten(self, value):
        if isinstance(value, list):
            flattened = []
            for item in value:
                flattened.extend(self._flatten(item))
            return flattened
        return [value]

    def __getitem__(self, index):
        return FakeTensor(self.data[index])

    def __add__(self, other):
        return FakeTensor(self._apply(self.data, self._coerce(other), lambda left, right: left + right))

    def __sub__(self, other):
        return FakeTensor(self._apply(self.data, self._coerce(other), lambda left, right: left - right))

    def __mul__(self, other):
        return FakeTensor(self._apply(self.data, self._coerce(other), lambda left, right: left * right))

    def __truediv__(self, other):
        return FakeTensor(self._apply(self.data, self._coerce(other), lambda left, right: left / right))

    def __float__(self) -> float:
        if isinstance(self.data, list):
            raise TypeError("Solo se puede convertir a float un FakeTensor escalar.")
        return float(self.data)


class FakeInferenceMode:
    def __enter__(self):
        return None

    def __exit__(self, exc_type, exc, tb):
        return False


def test_run_demucs_normalizes_and_rescales_outputs(tmp_path: Path, monkeypatch) -> None:
    settings = Settings(app_data_dir=tmp_path / "data", frontend_dist_dir=tmp_path / "frontend-dist")
    manager = JobManager(settings)

    source_path = tmp_path / "track.wav"
    source_path.write_bytes(b"wav")

    original_mix = FakeTensor(
        [
            [1.0, 3.0, 5.0],
            [2.0, 4.0, 6.0],
        ]
    )
    saved_stems: dict[str, list] = {}
    apply_calls: dict[str, list] = {}

    def fake_load_wav_tensor(_source: Path):
        return original_mix, 44100

    def fake_write_wav_tensor(destination: Path, audio: FakeTensor, sample_rate: int) -> None:
        assert sample_rate == 44100
        saved_stems[destination.stem] = audio.to_list()

    class FakeModel:
        samplerate = 44100
        sources = ("drums", "bass", "other", "vocals", "guitar", "piano")

        def __init__(self):
            self.eval_called = False

        def eval(self):
            self.eval_called = True

    fake_model = FakeModel()

    def fake_get_model(model_name: str):
        assert model_name == "htdemucs_6s"
        return fake_model

    def fake_apply_model(model, batch: FakeTensor, **kwargs):
        assert model is fake_model
        apply_calls["batch"] = batch.to_list()
        assert kwargs["device"].type == "cpu"
        normalized_mix = batch[0].to_list()
        repeated_sources = [copy.deepcopy(normalized_mix) for _ in model.sources]
        return FakeTensor([repeated_sources])

    fake_torch = types.ModuleType("torch")
    fake_torch.device = lambda name: types.SimpleNamespace(type=name)
    fake_torch.cuda = types.SimpleNamespace(is_available=lambda: False)
    fake_torch.inference_mode = FakeInferenceMode

    fake_demucs = types.ModuleType("demucs")
    fake_demucs.__path__ = []
    fake_apply_module = types.ModuleType("demucs.apply")
    fake_apply_module.apply_model = fake_apply_model
    fake_pretrained_module = types.ModuleType("demucs.pretrained")
    fake_pretrained_module.get_model = fake_get_model

    monkeypatch.setattr("app.services.jobs.load_wav_tensor", fake_load_wav_tensor)
    monkeypatch.setattr("app.services.jobs.write_wav_tensor", fake_write_wav_tensor)
    monkeypatch.setitem(sys.modules, "torch", fake_torch)
    monkeypatch.setitem(sys.modules, "demucs", fake_demucs)
    monkeypatch.setitem(sys.modules, "demucs.apply", fake_apply_module)
    monkeypatch.setitem(sys.modules, "demucs.pretrained", fake_pretrained_module)

    output_dir = manager._run_demucs("htdemucs_6s", source_path, tmp_path / "separated")

    assert fake_model.eval_called is True
    assert output_dir == tmp_path / "separated" / "htdemucs_6s" / "track"
    assert set(saved_stems) == {"drums", "bass", "other", "vocals", "guitar", "piano"}
    assert saved_stems["guitar"] == original_mix.to_list()
    assert saved_stems["piano"] == original_mix.to_list()

    normalized = apply_calls["batch"][0]
    assert normalized != original_mix.to_list()
    assert math.isclose(sum(sum(channel) for channel in normalized), 0.0, abs_tol=1e-6)
