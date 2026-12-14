import React from 'react';
import { AbsoluteFill, interpolate, Sequence, useCurrentFrame } from 'remotion';
import { Backdrop, PaletteConfig } from './Backdrop';
import { StudioFonts } from './fonts';
import { SceneRenderer, StudioSceneData } from './components/VisualScenes';

export interface SceneTimingSpec {
  id: string;
  startFrame: number;
  durationFrames: number;
}

export interface StudioVideoProps {
  aspect: '9x16' | '16x9';
  palette: PaletteConfig;
  scenes: StudioSceneData[];
  timings: SceneTimingSpec[];
}

const SceneTransition: React.FC<{
  durationFrames: number;
  isFirst: boolean;
  isLast: boolean;
  children: React.ReactNode;
}> = ({ durationFrames, isFirst, isLast, children }) => {
  const frame = useCurrentFrame();
  // Seamless cross-dissolve inside non-zero frames (isFirst starts at opacity 1 -> zero black frame #0!)
  const fadeIn = isFirst ? 1 : interpolate(frame, [0, 6], [0.65, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const fadeOut = isLast
    ? 1
    : interpolate(frame, [Math.max(1, durationFrames - 6), durationFrames], [1, 0.65], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
      });
  return <AbsoluteFill style={{ opacity: Math.min(fadeIn, fadeOut) }}>{children}</AbsoluteFill>;
};

export const StudioVideo: React.FC<StudioVideoProps> = ({ aspect, palette, scenes, timings }) => {
  const vertical = aspect === '9x16';

  return (
    <AbsoluteFill>
      <StudioFonts />
      <Backdrop palette={palette} />
      {timings.map((t, idx) => {
        const scene = scenes.find((s) => s.id === t.id) ?? scenes[idx % scenes.length];
        return (
          <Sequence key={t.id} from={t.startFrame} durationInFrames={t.durationFrames}>
            <SceneTransition durationFrames={t.durationFrames} isFirst={idx === 0} isLast={idx === timings.length - 1}>
              <SceneRenderer scene={scene} palette={palette} vertical={vertical} isFirst={idx === 0} />
            </SceneTransition>
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
};
