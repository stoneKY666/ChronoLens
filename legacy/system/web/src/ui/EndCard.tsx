import type { Lesson } from "../score/types";

export function EndCard({
  lesson,
  viewpoint,
  onReplay,
  onList,
}: {
  lesson: Lesson;
  viewpoint: "court" | "camp" | null;
  onReplay: () => void;
  onList: () => void;
}) {
  const claims = Object.keys(lesson.claims).length;
  return (
    <div className="endcard">
      <div className="endcard__inner">
        <p className="endcard__eyebrow">课 终</p>
        <h2>你看到的那条路</h2>

        <dl className="endcard__path">
          <div>
            <dt>人物</dt>
            <dd>{lesson.meta.person}</dd>
          </div>
          <div>
            <dt>视角</dt>
            <dd>{viewpoint === "camp" ? "看军中" : viewpoint === "court" ? "看朝廷" : "未选择（跳过第五幕）"}</dd>
          </div>
          <div>
            <dt>引用</dt>
            <dd>{claims} 条，可在讲堂逐句查阅</dd>
          </div>
        </dl>

        <p className="endcard__line">
          {viewpoint === "camp"
            ? "你从营帐里看这场召回：十年之功，废于一旦。"
            : viewpoint === "court"
              ? "你从宫城里看这道诏书：一日十二牌，天下不敢言。"
              : "你没有走进第五幕，所以这堂课没有立场——重看一次，选一个位置。"}
        </p>

        <div className="endcard__actions">
          <button onClick={onList}>查看首条出处</button>
          <button onClick={onReplay}>重看一遍</button>
        </div>
      </div>
    </div>
  );
}
