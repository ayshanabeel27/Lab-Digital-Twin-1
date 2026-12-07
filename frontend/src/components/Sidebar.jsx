import { NavLink } from "react-router-dom";
import { NAV_GROUPS } from "../config/navigation";
import Icon from "./common/Icon";

function Sidebar({ open, onNavigate }) {
  return (
    <aside className={`sidebar ${open ? "is-open" : ""}`} aria-label="Main navigation">
      <div className="brand">
        <span className="brand-mark" aria-hidden="true">
          <Icon name="cube" size={20} />
        </span>
        <div>
          <p className="brand-name">Lab Digital Twin</p>
          <p className="brand-sub">Smart Computer Lab · LAB01</p>
        </div>
      </div>

      <nav>
        {NAV_GROUPS.map((group) => (
          <div className="nav-group" key={group.title}>
            <p className="nav-group-title">{group.title}</p>
            <ul>
              {group.items.map((item) => (
                <li key={item.path}>
                  <NavLink
                    to={item.path}
                    end={item.path === "/"}
                    className={({ isActive }) => `nav-link ${isActive ? "is-active" : ""}`}
                    onClick={onNavigate}
                  >
                    <Icon name={item.icon} />
                    <span>{item.label}</span>
                    {item.phase > 2 && (
                      <span className="nav-tag" title={`Live data arrives in phase ${item.phase}`}>
                        P{item.phase}
                      </span>
                    )}
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </nav>
    </aside>
  );
}

export default Sidebar;
