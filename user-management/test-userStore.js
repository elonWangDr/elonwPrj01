var fso = new ActiveXObject("Scripting.FileSystemObject");
var currentDir = fso.GetAbsolutePathName(".");
var sourcePath = currentDir + "\\userStore.js";
var file = fso.OpenTextFile(sourcePath, 1);
var sourceCode = file.ReadAll();
file.Close();

eval(sourceCode);

function createMemoryStorage() {
  var data = {};
  return {
    getItem: function (key) {
      return data.hasOwnProperty(key) ? data[key] : null;
    },
    setItem: function (key, value) {
      data[key] = value;
    }
  };
}

function assertTrue(condition, message) {
  if (!condition) {
    throw new Error(message);
  }
}

(function runTests() {
  var store = new UserStore(createMemoryStorage(), "test-users");

  var first = store.addUser({ name: "张三", phone: "13800000000", email: "zhangsan@example.com" });
  assertTrue(first.ok, "First addUser should succeed");

  var second = store.addUser({ name: "李四", phone: "13800000000", email: "lisi@example.com" });
  assertTrue(!second.ok, "Duplicate phone should fail");

  var third = store.addUser({ name: "李四", phone: "13900000000", email: "lisi@example.com" });
  assertTrue(third.ok, "Third addUser should succeed");

  var queryByName = store.queryUsers("李四");
  assertTrue(queryByName.length === 1, "Query by name should return one record");

  var queryByPhone = store.queryUsers("1380");
  assertTrue(queryByPhone.length === 1, "Query by phone should return one record");

  var allUsers = store.getAllUsers();
  assertTrue(allUsers.length === 2, "Should have two users in total");

  WScript.Echo("PASS: userStore tests completed successfully.");
})();
