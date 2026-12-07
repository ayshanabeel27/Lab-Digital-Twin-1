import Icon from "./Icon";

function EmptyState({ icon = "info", title, children, tone = "neutral" }) {
  return (
    <div className={`empty-state empty-${tone}`} role={tone === "error" ? "alert" : undefined}>
      <Icon name={icon} size={22} />
      <div>
        <p className="empty-title">{title}</p>
        {children && <div className="empty-body">{children}</div>}
      </div>
    </div>
  );
}

export default EmptyState;
