const appDbName = process.env.MONGO_APP_DB;
const appUsername = process.env.MONGO_APP_USERNAME;
const appPassword = process.env.MONGO_APP_PASSWORD;

if (!appDbName || !appUsername || !appPassword) {
  throw new Error("MongoDB application user configuration is incomplete.");
}

db.getSiblingDB(appDbName).createUser({
  user: appUsername,
  pwd: appPassword,
  roles: [{ role: "readWrite", db: appDbName }],
});
