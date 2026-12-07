# DNSC e-Clearance Hub (IT312 Final Project — Track A)

The **DNSC e-Clearance Hub** replaces manual end-of-semester paper clearance with an integrated Python 3, Flask, SQLite, and Bootstrap 5 system[cite: 1, 2, 3]. It synchronizes the official student masterlist from the Registrar REST API, verifies and imports signed Library XML and Accounting CSV exports, enforces role-based access control across Student, Office Staff, and Administrator dashboards, generates masked Registrar reports (CSV, JSON, XML), and issues HMAC-signed digital clearance slips with QR codes[cite: 2, 3, 4].

---

## 1. Setup Steps

1. **Open a terminal in the project root folder:**
   ```bash
   cd "DNSC E-CLEARANCE HUB"