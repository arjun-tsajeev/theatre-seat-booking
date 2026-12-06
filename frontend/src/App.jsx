import { Link, NavLink, Route, Routes } from 'react-router-dom'
import TheatresPage from './pages/TheatresPage.jsx'
import TheatreShowsPage from './pages/TheatreShowsPage.jsx'
import SeatSelectionPage from './pages/SeatSelectionPage.jsx'
import CheckoutPage from './pages/CheckoutPage.jsx'
import MyBookingsPage from './pages/MyBookingsPage.jsx'
import AdminPage from './pages/AdminPage.jsx'

export default function App() {
  return (
    <>
      <header className="topbar">
        <div className="topbar-inner">
          <Link to="/" className="brand">
            <span className="brand-mark">🎬</span> SeatSpot
          </Link>
          <nav className="nav">
            <NavLink to="/" end>Theatres</NavLink>
            <NavLink to="/my-bookings">My bookings</NavLink>
            <NavLink to="/admin">Admin</NavLink>
          </nav>
        </div>
      </header>

      <main className="container">
        <Routes>
          <Route path="/" element={<TheatresPage />} />
          <Route path="/theatres/:theatreId" element={<TheatreShowsPage />} />
          <Route path="/shows/:showId" element={<SeatSelectionPage />} />
          <Route path="/checkout/:bookingId" element={<CheckoutPage />} />
          <Route path="/my-bookings" element={<MyBookingsPage />} />
          <Route path="/admin" element={<AdminPage />} />
          <Route
            path="*"
            element={
              <div className="empty">
                <h2>Page not found</h2>
                <Link to="/" className="btn btn-primary">Go to theatres</Link>
              </div>
            }
          />
        </Routes>
      </main>
    </>
  )
}
