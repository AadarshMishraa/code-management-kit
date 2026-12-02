const { readSession } = require('../auth');

const USERS = [
  { id: '1', name: 'Asha', role: 'admin' },
  { id: '2', name: 'Ravi', role: 'staff' },
];

function findUser(id) {
  return USERS.find((u) => u.id === String(id)) || null;
}

function listUsers() {
  return USERS.slice();
}

function currentUser(cookieHeader) {
  const id = readSession(cookieHeader);
  return id ? findUser(id) : null;
}

module.exports = { findUser, listUsers, currentUser };
