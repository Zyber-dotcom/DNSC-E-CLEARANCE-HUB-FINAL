// The ONE file that knows the Hub's URLs. They match docs/api_spec.md (base path /api).
const id = encodeURIComponent
export const EP = {
  login: '/login',
  logout: '/logout',
  me: '/me',
  clearanceOne: (sid) => `/clearance/${id(sid)}`,
  clearanceList: '/clearance',
  signoff: (sid, office) => `/clearance/${id(sid)}/${id(office)}/signoff`,
  hold: (sid, office) => `/clearance/${id(sid)}/${id(office)}/hold`,
  summary: '/summary',
  imports: '/imports',
  rejects: '/rejects',
  audit: '/audit',
  report: '/reports/registrar',
  slip: (sid) => `/slip/${id(sid)}`,
  slipVerify: '/slip/verify',
  deadline: '/deadline',
}
