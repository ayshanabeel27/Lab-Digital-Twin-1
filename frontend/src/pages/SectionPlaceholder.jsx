import PageHeader from "../components/common/PageHeader";
import EmptyState from "../components/common/EmptyState";

/** Honest placeholder for sections whose data source is built in a later phase. */
function SectionPlaceholder({ title, description, phase, needs, planned = [] }) {
  return (
    <>
      <PageHeader title={title} description={description} />
      <section className="panel">
        <EmptyState icon="info" title={`No data yet. This section goes live in phase ${phase}.`}>
          <p>{needs}</p>
        </EmptyState>
        {planned.length > 0 && (
          <>
            <h3 className="section-title">Planned for this section</h3>
            <ul className="plain-list">
              {planned.map((p) => <li key={p}>{p}</li>)}
            </ul>
          </>
        )}
      </section>
    </>
  );
}

export default SectionPlaceholder;
