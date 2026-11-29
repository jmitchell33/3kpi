import EternalPowersTable from './components/EternalPowersTable'

export default function App() {
  return (
    <div className="app">
      <div className="app-header">
        <h1>3KPI — Eternal Powers</h1>
        <p>Power unlock status per character</p>
      </div>
      <EternalPowersTable />
    </div>
  )
}
