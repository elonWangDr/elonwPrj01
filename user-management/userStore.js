(function (global) {
  function normalizeText(value) {
    if (value === undefined || value === null) {
      return "";
    }
    return String(value).replace(/^\s+|\s+$/g, "");
  }

  function defaultStorage() {
    return {
      getItem: function () {
        return null;
      },
      setItem: function () {
      }
    };
  }

  function UserStore(storage, storageKey) {
    this.storage = storage || defaultStorage();
    this.storageKey = storageKey || "users";
    this.users = this._loadUsers();
  }

  UserStore.prototype._loadUsers = function () {
    var raw = this.storage.getItem(this.storageKey);
    if (!raw) {
      return [];
    }
    try {
      var parsed = JSON.parse(raw);
      return parsed instanceof Array ? parsed : [];
    } catch (error) {
      return [];
    }
  };

  UserStore.prototype._saveUsers = function () {
    this.storage.setItem(this.storageKey, JSON.stringify(this.users));
  };

  UserStore.prototype.getAllUsers = function () {
    return this.users.slice();
  };

  UserStore.prototype.addUser = function (payload) {
    var name = normalizeText(payload && payload.name);
    var phone = normalizeText(payload && payload.phone);
    var email = normalizeText(payload && payload.email).toLowerCase();

    if (!name || !phone || !email) {
      return { ok: false, message: "name, phone and email are required" };
    }

    var exists = this.users.some(function (user) {
      return user.phone === phone || user.email === email;
    });

    if (exists) {
      return { ok: false, message: "phone or email already exists" };
    }

    var id = this.users.length > 0 ? this.users[this.users.length - 1].id + 1 : 1;
    var user = {
      id: id,
      name: name,
      phone: phone,
      email: email,
      createdAt: new Date().toISOString()
    };

    this.users.push(user);
    this._saveUsers();
    return { ok: true, user: user };
  };

  UserStore.prototype.queryUsers = function (keyword) {
    var key = normalizeText(keyword).toLowerCase();
    if (!key) {
      return this.getAllUsers();
    }

    return this.users.filter(function (user) {
      return (
        user.name.toLowerCase().indexOf(key) > -1 ||
        user.phone.toLowerCase().indexOf(key) > -1 ||
        user.email.toLowerCase().indexOf(key) > -1
      );
    });
  };

  UserStore.prototype.clearAll = function () {
    this.users = [];
    this._saveUsers();
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = UserStore;
  }

  global.UserStore = UserStore;
})(this);
