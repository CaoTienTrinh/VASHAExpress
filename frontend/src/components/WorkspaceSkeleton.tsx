import "../styles/workspace-loading.css";

export default function WorkspaceSkeleton() {
  return (
    <div
      className="ws-loading"
      role="status"
      aria-label="Đang tải không gian làm việc"
    >
      <div className="ws-loading-header" aria-hidden="true">
        <img
          src="/vasha-home/assets/homepage/logo.png"
          width="37"
          height="44"
          alt=""
        />
        <i />
        <div>
          <i />
          <i />
          <i />
        </div>
        <i />
      </div>
      <div className="ws-loading-body" aria-hidden="true">
        <div className="ws-loading-welcome">
          <div>
            <i />
            <i />
            <i />
            <i />
            <i />
          </div>
          <i />
        </div>
        <div className="ws-loading-modules">
          {[0, 1, 2].map((key) => (
            <div key={key}>
              <i />
              <i />
              <i />
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
