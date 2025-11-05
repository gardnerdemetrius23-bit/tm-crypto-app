const { useState, useEffect } = React;

function Dashboard() {
  const [coins, setCoins] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [lastUpdated, setLastUpdated] = useState(null);

  const fetchData = async () => {
    setLoading(true);
    try {
      const response = await fetch('/api/top-coins');
      if (!response.ok) {
        throw new Error(`HTTP error ${response.status}`);
      }
      const data = await response.json();
      setCoins(data);
      setLastUpdated(new Date());
      setLoading(false);
    } catch (err) {
      setError(err.toString());
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
    const intervalId = setInterval(fetchData, 5 * 60 * 1000); // refresh every 5 minutes
    return () => clearInterval(intervalId);
  }, []);

  const downloadCSV = () => {
    // Trigger browser to download the CSV by navigating to the endpoint
    window.open('/api/top-coins/csv', '_blank');
  };

  return (
    <div className="container">
      <h1>Top Undervalued Microcap Coins</h1>
      <div className="actions">
        <button onClick={fetchData} disabled={loading}>
          {loading ? 'Loading...' : 'Refresh'}
        </button>
        <button onClick={downloadCSV}>Download CSV</button>
      </div>
      {error && <div className="status">Error: {error}</div>}
      {lastUpdated && !loading && (
        <div className="status">Last updated: {lastUpdated.toLocaleString()}</div>
      )}
      <table>
        <thead>
          <tr>
            <th>#</th>
            <th>Symbol</th>
            <th>Name</th>
            <th>Price (USD)</th>
            <th>TM Grade</th>
            <th>Fundamental Grade</th>
            <th>Signal</th>
          </tr>
        </thead>
        <tbody>
          {coins.length === 0 && !loading && (
            <tr>
              <td colSpan="7" style={{ textAlign: 'center' }}>No coins found</td>
            </tr>
          )}
          {coins.map((coin) => (
            <tr key={coin.rank}>
              <td>{coin.rank}</td>
              <td>{coin.token_symbol}</td>
              <td>{coin.token_name}</td>
              <td>${coin.price != null ? coin.price.toFixed(6) : 'N/A'}</td>
              <td>{coin.tm_grade != null ? coin.tm_grade.toFixed(2) : 'N/A'}</td>
              <td>{coin.fundamental_grade != null ? coin.fundamental_grade.toFixed(2) : 'N/A'}</td>
              <td>{coin.signal || ''}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// Render the Dashboard component into the root element
ReactDOM.createRoot(document.getElementById('root')).render(<Dashboard />);