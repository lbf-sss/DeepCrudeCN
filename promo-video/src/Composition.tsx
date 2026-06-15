import {
  AbsoluteFill,
  Easing,
  interpolate,
  spring,
  useCurrentFrame,
} from "remotion";

const cyan = "#67e8f9";
const sky = "#38bdf8";
const violet = "#a78bfa";
const emerald = "#34d399";
const amber = "#f59e0b";
const rose = "#fb7185";
const slate = "#94a3b8";

const clamp = {
  extrapolateLeft: "clamp" as const,
  extrapolateRight: "clamp" as const,
};

const ease = Easing.bezier(0.16, 1, 0.3, 1);

const fade = (frame: number, start: number, end: number) =>
  interpolate(frame, [start, end], [0, 1], { ...clamp, easing: ease });

const exitFade = (frame: number, start: number, end: number) =>
  interpolate(frame, [start, end], [1, 0], { ...clamp, easing: ease });

const sceneOpacity = (frame: number, start: number, end: number) =>
  fade(frame, start, start + 18) * exitFade(frame, end - 18, end);

const SceneShell: React.FC<{
  children: React.ReactNode;
  start: number;
  end: number;
}> = ({ children, start, end }) => {
  const frame = useCurrentFrame();
  const opacity = sceneOpacity(frame, start, end);
  const y = interpolate(frame, [start, start + 22], [28, 0], {
    ...clamp,
    easing: ease,
  });

  return (
    <AbsoluteFill
      style={{
        opacity,
        transform: `translateY(${y}px)`,
        padding: "86px 110px",
        color: "#e2e8f0",
        fontFamily:
          '"Noto Sans SC", "Microsoft YaHei", "PingFang SC", sans-serif',
      }}
    >
      {children}
    </AbsoluteFill>
  );
};

const Background = () => {
  const frame = useCurrentFrame();
  const drift = frame * 0.24;
  const glow = interpolate(Math.sin(frame / 38), [-1, 1], [0.45, 1]);

  return (
    <AbsoluteFill
      style={{
        background:
          "radial-gradient(circle at 18% 12%, rgba(56,189,248,0.22), transparent 32%), radial-gradient(circle at 78% 10%, rgba(167,139,250,0.17), transparent 30%), linear-gradient(180deg, #030712 0%, #07101d 48%, #040912 100%)",
        overflow: "hidden",
        color: "#e2e8f0",
        fontFamily:
          '"Noto Sans SC", "Microsoft YaHei", "PingFang SC", sans-serif',
      }}
    >
      <div
        style={{
          position: "absolute",
          inset: 0,
          backgroundImage:
            "linear-gradient(rgba(148,163,184,0.055) 1px, transparent 1px), linear-gradient(90deg, rgba(148,163,184,0.055) 1px, transparent 1px)",
          backgroundSize: "88px 88px",
          transform: `translate3d(${-drift % 88}px, ${(-drift * 0.5) % 88}px, 0)`,
        }}
      />
      <div
        style={{
          position: "absolute",
          inset: "auto -180px -280px auto",
          width: 780,
          height: 780,
          borderRadius: 999,
          background: `radial-gradient(circle, rgba(103,232,249,${0.11 * glow}), transparent 66%)`,
          filter: "blur(22px)",
        }}
      />
      <div
        style={{
          position: "absolute",
          left: 118,
          right: 118,
          bottom: 54,
          height: 1,
          background:
            "linear-gradient(90deg, transparent, rgba(103,232,249,0.7), rgba(167,139,250,0.45), transparent)",
          opacity: 0.7,
        }}
      />
    </AbsoluteFill>
  );
};

const Kicker: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <div
    style={{
      display: "flex",
      alignItems: "center",
      gap: 14,
      color: "#c4b5fd",
      fontSize: 18,
      fontWeight: 800,
      letterSpacing: 5,
      textTransform: "uppercase",
    }}
  >
    <span
      style={{
        width: 56,
        height: 2,
        background: `linear-gradient(90deg, rgba(196,181,253,0.18), ${cyan})`,
      }}
    />
    {children}
  </div>
);

const Glass: React.FC<{
  children: React.ReactNode;
  style?: React.CSSProperties;
}> = ({ children, style }) => (
  <div
    style={{
      border: "1px solid rgba(148,163,184,0.2)",
      background:
        "linear-gradient(180deg, rgba(15,23,42,0.78), rgba(8,17,31,0.92))",
      boxShadow: "0 28px 80px rgba(2,6,23,0.46)",
      backdropFilter: "blur(18px)",
      borderRadius: 8,
      position: "relative",
      overflow: "hidden",
      ...style,
    }}
  >
    <div
      style={{
        position: "absolute",
        inset: 0,
        background:
          "linear-gradient(115deg, rgba(255,255,255,0.08), transparent 28%), radial-gradient(circle at top right, rgba(125,211,252,0.16), transparent 28%)",
        pointerEvents: "none",
      }}
    />
    <div style={{ position: "relative" }}>{children}</div>
  </div>
);

const NumberTick: React.FC<{
  value: string;
  label: string;
  color?: string;
  delay?: number;
}> = ({ value, label, color = cyan, delay = 0 }) => {
  const frame = useCurrentFrame();
  const scale = spring({
    frame: frame - delay,
    fps: 30,
    config: { damping: 16, stiffness: 110 },
  });

  return (
    <Glass style={{ padding: "26px 30px", minWidth: 245 }}>
      <div style={{ color: slate, fontSize: 18 }}>{label}</div>
      <div
        style={{
          marginTop: 10,
          color,
          fontSize: 46,
          fontWeight: 900,
          transform: `scale(${Math.min(scale, 1)})`,
          transformOrigin: "left center",
        }}
      >
        {value}
      </div>
    </Glass>
  );
};

const HeroScene = () => {
  const frame = useCurrentFrame();
  const titleProgress = fade(frame, 8, 44);
  const chips = ["全域库存", "价差套利", "风险沙盘", "舆情雷达"];

  return (
    <SceneShell start={0} end={185}>
      <div style={{ display: "grid", gridTemplateColumns: "1.05fr 0.95fr", gap: 56 }}>
        <div style={{ paddingTop: 42 }}>
          <Kicker>DeepCrudeCN</Kicker>
          <h1
            style={{
              margin: "42px 0 0",
              fontSize: 82,
              lineHeight: 1.02,
              letterSpacing: 0,
              fontWeight: 900,
              maxWidth: 780,
              opacity: titleProgress,
              transform: `translateY(${interpolate(titleProgress, [0, 1], [26, 0])}px)`,
            }}
          >
            原油数据智能决策中枢
          </h1>
          <p
            style={{
              marginTop: 30,
              maxWidth: 760,
              fontSize: 30,
              lineHeight: 1.55,
              color: "#cbd5e1",
              opacity: fade(frame, 40, 72),
            }}
          >
            把库存热力、价差异常、风险推演与本土舆情信号，收敛为一个可视、可用、可决策的分析工作台。
          </p>
          <div style={{ display: "flex", gap: 16, marginTop: 42 }}>
            {chips.map((chip, index) => (
              <div
                key={chip}
                style={{
                  border: "1px solid rgba(125,211,252,0.32)",
                  background: "rgba(8,17,31,0.72)",
                  padding: "14px 21px",
                  borderRadius: 999,
                  color: index % 2 ? "#ddd6fe" : cyan,
                  fontSize: 20,
                  fontWeight: 800,
                  opacity: fade(frame, 64 + index * 7, 90 + index * 7),
                }}
              >
                {chip}
              </div>
            ))}
          </div>
        </div>

        <Glass style={{ height: 720, padding: 34 }}>
          <DashboardMock compact={false} frameOffset={frame} />
        </Glass>
      </div>
    </SceneShell>
  );
};

const DashboardMock: React.FC<{ compact: boolean; frameOffset: number }> = ({
  compact,
  frameOffset,
}) => {
  const pulse = interpolate(Math.sin(frameOffset / 18), [-1, 1], [0.55, 1]);
  const rows = [0.78, 0.64, 0.89, 0.71, 0.58];

  return (
    <div style={{ height: "100%", display: "grid", gridTemplateRows: "auto 1fr", gap: 20 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <div>
          <div style={{ color: slate, fontSize: compact ? 14 : 18 }}>Live Market Console</div>
          <div style={{ color: "#f8fafc", fontSize: compact ? 28 : 36, fontWeight: 900 }}>
            数据链路在线
          </div>
        </div>
        <div
          style={{
            color: emerald,
            border: "1px solid rgba(52,211,153,0.35)",
            padding: "10px 14px",
            borderRadius: 999,
            fontWeight: 800,
            fontSize: compact ? 14 : 17,
          }}
        >
          API READY
        </div>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "1.05fr 0.95fr", gap: 18 }}>
        <div
          style={{
            border: "1px solid rgba(148,163,184,0.18)",
            background: "rgba(2,6,23,0.42)",
            borderRadius: 8,
            position: "relative",
            overflow: "hidden",
          }}
        >
          {[0, 1, 2, 3, 4].map((i) => (
            <span
              key={i}
              style={{
                position: "absolute",
                left: `${22 + i * 13}%`,
                top: `${26 + ((i * 17) % 40)}%`,
                width: 18 + i * 4,
                height: 18 + i * 4,
                borderRadius: 999,
                background: i % 2 ? amber : emerald,
                boxShadow: `0 0 ${34 + i * 5}px ${i % 2 ? amber : emerald}`,
                opacity: pulse * (0.52 + i * 0.07),
              }}
            />
          ))}
          <div
            style={{
              position: "absolute",
              left: 30,
              right: 30,
              bottom: 26,
              color: "#e2e8f0",
              fontSize: compact ? 17 : 22,
              fontWeight: 800,
            }}
          >
            库存热力与利用率联动
          </div>
        </div>
        <div style={{ display: "grid", gap: 14 }}>
          {rows.map((row, index) => (
            <div key={index}>
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  color: slate,
                  fontSize: compact ? 13 : 16,
                  marginBottom: 8,
                }}
              >
                <span>{["库存", "价差", "风险", "舆情", "预警"][index]}</span>
                <span>{Math.round(row * 100)}%</span>
              </div>
              <div
                style={{
                  height: compact ? 8 : 10,
                  borderRadius: 999,
                  background: "rgba(148,163,184,0.12)",
                  overflow: "hidden",
                }}
              >
                <div
                  style={{
                    width: `${row * interpolate(Math.sin(frameOffset / 24 + index), [-1, 1], [88, 104])}%`,
                    height: "100%",
                    background: `linear-gradient(90deg, ${index === 2 ? rose : sky}, ${index === 4 ? amber : cyan})`,
                  }}
                />
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

const InventoryScene = () => {
  const frame = useCurrentFrame();
  const local = frame - 155;

  return (
    <SceneShell start={155} end={365}>
      <Kicker>Inventory Intelligence</Kicker>
      <div style={{ display: "grid", gridTemplateColumns: "0.85fr 1.15fr", gap: 42, marginTop: 30 }}>
        <div>
          <h2 style={{ fontSize: 64, lineHeight: 1.08, margin: 0, fontWeight: 900 }}>
            看见库存变化，
            <br />
            先一步识别供需压力
          </h2>
          <p style={{ marginTop: 26, color: "#cbd5e1", fontSize: 27, lineHeight: 1.55 }}>
            舟山、山东等油库点位联动展示，库存水平、变化率和单体历史曲线同屏呈现。
          </p>
          <div style={{ display: "flex", gap: 18, marginTop: 36 }}>
            <NumberTick value="350万方" label="总库存" color={cyan} delay={168} />
            <NumberTick value="78.4%" label="利用率" color={emerald} delay={188} />
          </div>
        </div>
        <Glass style={{ height: 660, padding: 34 }}>
          <MapPanel frame={local} />
        </Glass>
      </div>
    </SceneShell>
  );
};

const MapPanel: React.FC<{ frame: number }> = ({ frame }) => {
  const points = [
    { x: 66, y: 42, c: emerald, label: "舟山" },
    { x: 52, y: 34, c: amber, label: "青岛" },
    { x: 58, y: 54, c: emerald, label: "日照" },
    { x: 44, y: 28, c: sky, label: "烟台" },
  ];

  return (
    <div style={{ height: "100%", position: "relative" }}>
      <div style={{ color: slate, fontSize: 18 }}>空间热力与库存反演</div>
      <div style={{ color: "#f8fafc", fontSize: 34, fontWeight: 900, marginTop: 6 }}>
        全域库存监控看板
      </div>
      <div
        style={{
          position: "absolute",
          left: 0,
          right: 0,
          top: 92,
          bottom: 0,
          borderRadius: 8,
          border: "1px solid rgba(148,163,184,0.16)",
          background:
            "radial-gradient(circle at 60% 40%, rgba(103,232,249,0.17), transparent 24%), linear-gradient(135deg, rgba(15,23,42,0.86), rgba(2,6,23,0.52))",
          overflow: "hidden",
        }}
      >
        {[...Array(8)].map((_, i) => (
          <div
            key={i}
            style={{
              position: "absolute",
              left: `${10 + i * 11}%`,
              top: 0,
              bottom: 0,
              width: 1,
              background: "rgba(148,163,184,0.08)",
            }}
          />
        ))}
        {[...Array(6)].map((_, i) => (
          <div
            key={i}
            style={{
              position: "absolute",
              left: 0,
              right: 0,
              top: `${16 + i * 14}%`,
              height: 1,
              background: "rgba(148,163,184,0.08)",
            }}
          />
        ))}
        {points.map((point, index) => {
          const size = 24 + interpolate(Math.sin(frame / 12 + index), [-1, 1], [0, 12]);
          return (
            <div key={point.label}>
              <div
                style={{
                  position: "absolute",
                  left: `${point.x}%`,
                  top: `${point.y}%`,
                  width: size,
                  height: size,
                  marginLeft: -size / 2,
                  marginTop: -size / 2,
                  borderRadius: 999,
                  background: point.c,
                  boxShadow: `0 0 42px ${point.c}`,
                  opacity: fade(frame, index * 8, 30 + index * 8),
                }}
              />
              <div
                style={{
                  position: "absolute",
                  left: `calc(${point.x}% + 18px)`,
                  top: `calc(${point.y}% - 15px)`,
                  color: "#e2e8f0",
                  fontSize: 18,
                  fontWeight: 800,
                }}
              >
                {point.label}
              </div>
            </div>
          );
        })}
        <LineChart color={cyan} top={390} left={46} width={725} height={115} frame={frame} />
      </div>
    </div>
  );
};

const SpreadRiskScene = () => {
  const frame = useCurrentFrame();
  const local = frame - 330;

  return (
    <SceneShell start={330} end={590}>
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 38 }}>
        <Glass style={{ height: 782, padding: 38 }}>
          <Kicker>Spread Monitor</Kicker>
          <h2 style={{ fontSize: 50, lineHeight: 1.1, margin: "24px 0 14px", fontWeight: 900 }}>
            价差套利分析仪
          </h2>
          <p style={{ fontSize: 24, color: "#cbd5e1", lineHeight: 1.5, margin: 0 }}>
            SC-Brent 价差、Z-Score 异常和历史信号同步更新。
          </p>
          <div style={{ display: "flex", gap: 18, marginTop: 28 }}>
            <NumberTick value="+2.13σ" label="当前偏离" color={amber} delay={350} />
            <NumberTick value="警戒" label="交易信号" color={rose} delay={370} />
          </div>
          <div style={{ position: "relative", marginTop: 38, height: 300 }}>
            <LineChart color={amber} top={18} left={0} width={760} height={260} frame={local} />
            <div
              style={{
                position: "absolute",
                left: 30,
                right: 30,
                top: 127,
                height: 2,
                background: "rgba(251,113,133,0.45)",
              }}
            />
          </div>
        </Glass>
        <Glass style={{ height: 782, padding: 38 }}>
          <Kicker>Scenario Lab</Kicker>
          <h2 style={{ fontSize: 50, lineHeight: 1.1, margin: "24px 0 14px", fontWeight: 900 }}>
            风险推演沙盘
          </h2>
          <p style={{ fontSize: 24, color: "#cbd5e1", lineHeight: 1.5, margin: 0 }}>
            实时特征流和手工情景双模式，支持比赛现场直接演示应急推演。
          </p>
          <RiskGauge frame={local} />
        </Glass>
      </div>
    </SceneShell>
  );
};

const RiskGauge: React.FC<{ frame: number }> = ({ frame }) => {
  const risk = interpolate(frame, [0, 120], [0.28, 0.72], { ...clamp, easing: ease });
  const angle = -120 + risk * 240;

  return (
    <div style={{ marginTop: 70, height: 410, position: "relative" }}>
      <div
        style={{
          position: "absolute",
          left: "50%",
          top: 42,
          width: 360,
          height: 360,
          marginLeft: -180,
          borderRadius: 999,
          background:
            "conic-gradient(from 220deg, #34d399 0deg, #f59e0b 115deg, #fb7185 235deg, rgba(148,163,184,0.12) 236deg)",
          maskImage: "radial-gradient(circle, transparent 0 58%, black 59%)",
        }}
      />
      <div
        style={{
          position: "absolute",
          left: "50%",
          top: 221,
          width: 170,
          height: 6,
          background: "#e2e8f0",
          transformOrigin: "0 50%",
          transform: `rotate(${angle}deg)`,
          boxShadow: "0 0 28px rgba(103,232,249,0.65)",
        }}
      />
      <div
        style={{
          position: "absolute",
          left: "50%",
          top: 190,
          width: 64,
          height: 64,
          marginLeft: -32,
          borderRadius: 999,
          background: "#020617",
          border: `2px solid ${cyan}`,
        }}
      />
      <div
        style={{
          position: "absolute",
          left: 0,
          right: 0,
          bottom: 0,
          textAlign: "center",
        }}
      >
        <div style={{ color: slate, fontSize: 20 }}>综合风险等级</div>
        <div style={{ color: amber, fontSize: 58, fontWeight: 900 }}>中高</div>
      </div>
    </div>
  );
};

const SentimentFinalScene = () => {
  const frame = useCurrentFrame();
  const local = frame - 560;
  const words = [
    ["政策", 30, cyan],
    ["OPEC", 26, violet],
    ["地缘", 25, rose],
    ["炼厂", 22, emerald],
    ["库存", 24, sky],
    ["需求", 21, amber],
    ["进口", 20, "#cbd5e1"],
  ] as const;

  return (
    <SceneShell start={560} end={900}>
      <div style={{ display: "grid", gridTemplateColumns: "0.95fr 1.05fr", gap: 44 }}>
        <div>
          <Kicker>Signal Radar</Kicker>
          <h2 style={{ fontSize: 64, lineHeight: 1.08, margin: "30px 0 0", fontWeight: 900 }}>
            本土舆情雷达，
            <br />
            捕捉可交易扰动
          </h2>
          <p style={{ marginTop: 28, color: "#cbd5e1", fontSize: 27, lineHeight: 1.55 }}>
            舆情趋势、词云与重点新闻并排呈现，让情绪信号进入同一决策链路。
          </p>
          <Glass style={{ marginTop: 40, padding: "32px 36px" }}>
            <div style={{ color: slate, fontSize: 18 }}>Competition Demo</div>
            <div style={{ fontSize: 42, fontWeight: 900, marginTop: 8 }}>
              一个仪表台，贯通四条原油分析链路
            </div>
          </Glass>
        </div>
        <Glass style={{ height: 665, padding: 36 }}>
          <div style={{ color: slate, fontSize: 18 }}>多源舆情聚合</div>
          <div style={{ color: "#f8fafc", fontSize: 34, fontWeight: 900, marginTop: 6 }}>
            本土舆情雷达
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "0.92fr 1.08fr", gap: 20, marginTop: 34 }}>
            <div
              style={{
                height: 430,
                border: "1px solid rgba(148,163,184,0.16)",
                background: "rgba(2,6,23,0.45)",
                borderRadius: 8,
                position: "relative",
                overflow: "hidden",
              }}
            >
              {words.map(([word, size, color], index) => (
                <div
                  key={word}
                  style={{
                    position: "absolute",
                    left: `${12 + ((index * 29) % 62)}%`,
                    top: `${16 + ((index * 19) % 58)}%`,
                    color,
                    fontSize: size,
                    fontWeight: 900,
                    opacity: fade(local, index * 8, 38 + index * 8),
                    transform: `scale(${interpolate(Math.sin(local / 18 + index), [-1, 1], [0.94, 1.08])})`,
                  }}
                >
                  {word}
                </div>
              ))}
            </div>
            <div style={{ display: "grid", gap: 14 }}>
              {["国内成品油预期调整", "港口库存边际变化", "宏观风险偏好回暖", "重点产油国会议临近"].map((news, i) => (
                <div
                  key={news}
                  style={{
                    padding: "18px 20px",
                    border: "1px solid rgba(148,163,184,0.16)",
                    background: "rgba(15,23,42,0.56)",
                    borderRadius: 8,
                    opacity: fade(local, 28 + i * 10, 58 + i * 10),
                  }}
                >
                  <div style={{ fontSize: 20, fontWeight: 850 }}>{news}</div>
                  <div style={{ color: slate, fontSize: 15, marginTop: 8 }}>
                    情绪扰动 · 信号同步更新
                  </div>
                </div>
              ))}
            </div>
          </div>
        </Glass>
      </div>
      <FinalLockup frame={frame} />
    </SceneShell>
  );
};

const FinalLockup: React.FC<{ frame: number }> = ({ frame }) => {
  const opacity = fade(frame, 790, 830);
  const y = interpolate(frame, [790, 840], [40, 0], { ...clamp, easing: ease });

  return (
    <div
      style={{
        position: "absolute",
        left: 110,
        right: 110,
        bottom: 76,
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        opacity,
        transform: `translateY(${y}px)`,
      }}
    >
      <div>
        <div style={{ color: cyan, fontSize: 28, fontWeight: 900 }}>DeepCrudeCN</div>
        <div style={{ color: "#e2e8f0", fontSize: 48, fontWeight: 950, marginTop: 6 }}>
          原油研究，从数据链路走向决策中枢
        </div>
      </div>
      <div
        style={{
          border: "1px solid rgba(103,232,249,0.45)",
          padding: "18px 26px",
          borderRadius: 999,
          color: "#f8fafc",
          fontSize: 22,
          fontWeight: 900,
          background: "rgba(8,17,31,0.78)",
        }}
      >
        现场演示版
      </div>
    </div>
  );
};

const LineChart: React.FC<{
  color: string;
  top: number;
  left: number;
  width: number;
  height: number;
  frame: number;
}> = ({ color, top, left, width, height, frame }) => {
  const progress = interpolate(frame, [0, 100], [0, 1], { ...clamp, easing: ease });
  const points = Array.from({ length: 22 }, (_, i) => {
    const x = left + (i / 21) * width;
    const wave = Math.sin(i * 0.78 + frame / 18) * 0.33 + Math.cos(i * 0.32) * 0.2;
    const y = top + height * (0.5 - wave);
    return `${x},${y}`;
  });
  const visiblePoints = points.slice(0, Math.max(2, Math.floor(points.length * progress)));

  return (
    <svg
      width="100%"
      height="100%"
      viewBox="0 0 820 330"
      style={{ position: "absolute", inset: 0, overflow: "visible" }}
    >
      {[0, 1, 2, 3].map((i) => (
        <line
          key={i}
          x1={left}
          x2={left + width}
          y1={top + (height / 3) * i}
          y2={top + (height / 3) * i}
          stroke="rgba(148,163,184,0.12)"
          strokeWidth="1"
        />
      ))}
      <polyline
        points={visiblePoints.join(" ")}
        fill="none"
        stroke={color}
        strokeWidth="5"
        strokeLinecap="round"
        strokeLinejoin="round"
        filter="drop-shadow(0 0 14px rgba(103,232,249,0.55))"
      />
    </svg>
  );
};

export const MyComposition = () => {
  return (
    <AbsoluteFill>
      <Background />
      <HeroScene />
      <InventoryScene />
      <SpreadRiskScene />
      <SentimentFinalScene />
    </AbsoluteFill>
  );
};
