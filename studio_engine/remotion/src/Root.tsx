import React from 'react';
import { Composition, Still } from 'remotion';
import { StudioVideo, StudioVideoProps } from './Composition';
import { StudioThumbnail, ThumbnailProps } from './Thumbnail';

const DEFAULT_PALETTE = {
  id: 'dark_doc',
  name: 'Tools4GenZ Documentary Dark',
  mode: 'dark' as const,
  bgPrimary: '#080B14',
  bgSecondary: '#111827',
  cardBg: 'rgba(17, 24, 39, 0.88)',
  cardBorder: 'rgba(248, 250, 252, 0.14)',
  gridLine: 'rgba(248, 250, 252, 0.045)',
  text: '#F8FAFC',
  textMuted: '#94A3B8',
  accent: '#00E5FF',
  secondary: '#8B5CF6',
  success: '#22C55E',
  warning: '#F59E0B',
  error: '#FF4757',
};

const DEFAULT_VIDEO_PROPS: StudioVideoProps = {
  aspect: '9x16',
  palette: DEFAULT_PALETTE,
  scenes: [
    {
      id: 'scene_01',
      primitive: 'kinetic_hook',
      headline: 'Visual Engine',
      accent_mode: 'accent',
      broll_key: 'code_scroll',
      illustrative: true,
      visual_spec: { metric_from: 0, metric_to: 98, metric_unit: '%', metric_label: 'Audio-First Sync' },
    },
  ],
  timings: [{ id: 'scene_01', startFrame: 0, durationFrames: 120 }],
};

const DEFAULT_THUMB_PROPS: ThumbnailProps = {
  channelName: 'Tools4genz',
  headline: 'AI Documentary Engine',
  subline: 'Motion Graphics + Gemini Live',
  palette: DEFAULT_PALETTE,
};

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="StudioVertical"
        component={StudioVideo as unknown as React.ComponentType<Record<string, unknown>>}
        width={1080}
        height={1920}
        fps={30}
        durationInFrames={120}
        defaultProps={DEFAULT_VIDEO_PROPS as unknown as Record<string, unknown>}
        calculateMetadata={({ props }) => {
          const typed = props as unknown as StudioVideoProps;
          const total = (typed.timings || []).reduce((acc, s) => acc + s.durationFrames, 0) || 120;
          return { durationInFrames: total, width: 1080, height: 1920, fps: 30 };
        }}
      />
      <Composition
        id="StudioLandscape"
        component={StudioVideo as unknown as React.ComponentType<Record<string, unknown>>}
        width={1920}
        height={1080}
        fps={30}
        durationInFrames={120}
        defaultProps={{ ...DEFAULT_VIDEO_PROPS, aspect: '16x9' } as unknown as Record<string, unknown>}
        calculateMetadata={({ props }) => {
          const typed = props as unknown as StudioVideoProps;
          const total = (typed.timings || []).reduce((acc, s) => acc + s.durationFrames, 0) || 120;
          return { durationInFrames: total, width: 1920, height: 1080, fps: 30 };
        }}
      />
      <Still
        id="StudioThumbnail"
        component={StudioThumbnail as unknown as React.ComponentType<Record<string, unknown>>}
        width={1280}
        height={720}
        defaultProps={DEFAULT_THUMB_PROPS as unknown as Record<string, unknown>}
      />
    </>
  );
};
