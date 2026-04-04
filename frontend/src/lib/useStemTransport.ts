import { useEffect, useEffectEvent, useMemo, useRef, useState } from "react";
import type { JobArtifacts, StemMixState } from "./types";

const DRIFT_TOLERANCE = 0.08;

function createAudio(url: string) {
  const audio = new Audio(url);
  audio.preload = "auto";
  return audio;
}

export function useStemTransport(artifacts: JobArtifacts | null) {
  const masterRef = useRef<HTMLAudioElement | null>(null);
  const stemsRef = useRef<Map<string, HTMLAudioElement>>(new Map());
  const rafRef = useRef<number | null>(null);

  const [mixState, setMixState] = useState<StemMixState>({});
  const [duration, setDuration] = useState(0);
  const [currentTime, setCurrentTime] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [isReady, setIsReady] = useState(false);

  useEffect(() => {
    if (!artifacts) {
      setMixState({});
      return;
    }
    setMixState(
      Object.fromEntries(
        artifacts.stems.map((stem) => [
          stem.name,
          {
            muted: false,
            solo: false,
          },
        ]),
      ),
    );
  }, [artifacts]);

  const soloedStems = useMemo(
    () => Object.entries(mixState).filter(([, state]) => state.solo).map(([name]) => name),
    [mixState],
  );

  const applyVolumes = useEffectEvent(() => {
    for (const [stemName, audio] of stemsRef.current.entries()) {
      const state = mixState[stemName];
      const allowed = soloedStems.length > 0 ? soloedStems.includes(stemName) : !state?.muted;
      audio.volume = allowed ? 1 : 0;
    }
  });

  const syncToMaster = useEffectEvent(() => {
    const master = masterRef.current;
    if (!master) {
      return;
    }
    const baseTime = master.currentTime;
    for (const audio of stemsRef.current.values()) {
      if (Math.abs(audio.currentTime - baseTime) > DRIFT_TOLERANCE) {
        audio.currentTime = baseTime;
      }
    }
    setCurrentTime(baseTime);
  });

  useEffect(() => {
    applyVolumes();
  }, [applyVolumes, mixState, soloedStems]);

  useEffect(() => {
    if (!artifacts) {
      masterRef.current?.pause();
      stemsRef.current.forEach((audio) => audio.pause());
      stemsRef.current.clear();
      masterRef.current = null;
      setDuration(0);
      setCurrentTime(0);
      setIsPlaying(false);
      setIsReady(false);
      return;
    }

    const master = createAudio(artifacts.masterPreviewUrl);
    master.muted = true;
    masterRef.current = master;

    const players = new Map<string, HTMLAudioElement>();
    artifacts.stems.forEach((stem) => {
      players.set(stem.name, createAudio(stem.previewUrl));
    });
    stemsRef.current = players;

    const handleLoadedMetadata = () => {
      setDuration(master.duration || 0);
      setIsReady(true);
    };
    const handleEnded = () => {
      setIsPlaying(false);
      setCurrentTime(master.duration || 0);
      players.forEach((audio) => {
        audio.pause();
      });
    };

    master.addEventListener("loadedmetadata", handleLoadedMetadata);
    master.addEventListener("ended", handleEnded);
    setCurrentTime(0);
    setDuration(0);
    setIsPlaying(false);
    setIsReady(false);

    return () => {
      if (rafRef.current) {
        cancelAnimationFrame(rafRef.current);
      }
      master.pause();
      master.removeEventListener("loadedmetadata", handleLoadedMetadata);
      master.removeEventListener("ended", handleEnded);
      players.forEach((audio) => {
        audio.pause();
        audio.src = "";
      });
      master.src = "";
    };
  }, [artifacts]);

  useEffect(() => {
    if (!isPlaying) {
      if (rafRef.current) {
        cancelAnimationFrame(rafRef.current);
        rafRef.current = null;
      }
      return;
    }

    const tick = () => {
      syncToMaster();
      rafRef.current = requestAnimationFrame(tick);
    };

    rafRef.current = requestAnimationFrame(tick);
    return () => {
      if (rafRef.current) {
        cancelAnimationFrame(rafRef.current);
      }
    };
  }, [isPlaying, syncToMaster]);

  async function play() {
    const master = masterRef.current;
    if (!master) {
      return;
    }
    for (const audio of stemsRef.current.values()) {
      audio.currentTime = master.currentTime;
    }
    applyVolumes();
    await master.play();
    await Promise.allSettled(Array.from(stemsRef.current.values()).map((audio) => audio.play()));
    setIsPlaying(true);
  }

  function pause() {
    masterRef.current?.pause();
    stemsRef.current.forEach((audio) => audio.pause());
    setIsPlaying(false);
  }

  function seek(time: number) {
    const master = masterRef.current;
    if (!master) {
      return;
    }
    const nextTime = Math.max(0, Math.min(time, duration || 0));
    master.currentTime = nextTime;
    stemsRef.current.forEach((audio) => {
      audio.currentTime = nextTime;
    });
    setCurrentTime(nextTime);
  }

  function toggleMute(name: string) {
    setMixState((current) => ({
      ...current,
      [name]: {
        ...current[name],
        muted: !current[name]?.muted,
      },
    }));
  }

  function toggleSolo(name: string) {
    setMixState((current) => ({
      ...current,
      [name]: {
        ...current[name],
        solo: !current[name]?.solo,
      },
    }));
  }

  return {
    currentTime,
    duration,
    isPlaying,
    isReady,
    mixState,
    play,
    pause,
    seek,
    toggleMute,
    toggleSolo,
  };
}
