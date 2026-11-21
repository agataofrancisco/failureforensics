// Árvore de spans com barra proporcional à duração. Cada linha tem id HTML `span-<id>` para os links.

export default function SpanTree({ nodes }) {
  if (!nodes || nodes.length === 0) return <p className="muted">Sem spans.</p>;
  const total = maxEnd(nodes) || 1;
  return (
    <ul className="tree" role="tree">
      {nodes.map((node) => (
        <TreeNode key={node.span_id} node={node} total={total} />
      ))}
    </ul>
  );
}

function TreeNode({ node, total }) {
  const left = Math.min(100, (node.start_offset_ms / total) * 100);
  const width = Math.max(0.5, Math.min(100 - left, (node.duration_ms / total) * 100));
  return (
    <li id={`span-${node.span_id}`} role="treeitem" aria-expanded={node.children.length > 0 ? true : undefined}>
      <div className={`span-row status-${node.status}`}>
        <span className="span-name">
          <span className="kind">{node.kind}</span> {node.name}
          {node.orphan && <span className="tag">órfão</span>}
        </span>
        <span className="span-bar" aria-hidden="true">
          <span style={{ left: `${left}%`, width: `${width}%` }} />
        </span>
        <span className="span-meta">
          {node.start_offset_ms} ms · {node.duration_ms} ms · {node.status}
        </span>
      </div>
      {node.attributes && Object.keys(node.attributes).length > 0 && (
        <details>
          <summary>atributos</summary>
          <dl className="attrs">
            {Object.entries(node.attributes).map(([key, value]) => (
              <div key={key}>
                <dt>{key}</dt>
                <dd>{String(value)}</dd>
              </div>
            ))}
          </dl>
        </details>
      )}
      {node.children.length > 0 && (
        <ul role="group">
          {node.children.map((child) => (
            <TreeNode key={child.span_id} node={child} total={total} />
          ))}
        </ul>
      )}
    </li>
  );
}

function maxEnd(nodes) {
  let max = 0;
  const walk = (list) => {
    for (const n of list) {
      max = Math.max(max, n.start_offset_ms + n.duration_ms);
      walk(n.children || []);
    }
  };
  walk(nodes);
  return max;
}
