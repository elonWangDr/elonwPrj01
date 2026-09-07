(function () {
  var store = new UserStore(window.localStorage, "user-management-data");

  var form = document.getElementById("add-user-form");
  var addMessage = document.getElementById("add-message");
  var tableBody = document.getElementById("user-table-body");
  var emptyTip = document.getElementById("empty-tip");
  var queryInput = document.getElementById("query-keyword");
  var queryButton = document.getElementById("query-button");
  var resetButton = document.getElementById("reset-button");

  function setMessage(text, isError) {
    addMessage.className = "message " + (isError ? "error" : "success");
    addMessage.innerText = text;
  }

  function formatDate(isoDate) {
    var date = new Date(isoDate);
    if (isNaN(date.getTime())) {
      return "-";
    }
    return date.toLocaleString();
  }

  function renderUsers(users) {
    tableBody.innerHTML = "";

    if (!users || users.length === 0) {
      emptyTip.style.display = "block";
      return;
    }

    emptyTip.style.display = "none";

    users.forEach(function (user) {
      var row = document.createElement("tr");
      row.innerHTML =
        "<td>" + user.id + "</td>" +
        "<td>" + user.name + "</td>" +
        "<td>" + user.phone + "</td>" +
        "<td>" + user.email + "</td>" +
        "<td>" + formatDate(user.createdAt) + "</td>";
      tableBody.appendChild(row);
    });
  }

  function handleAddUser(event) {
    event.preventDefault();

    var formData = {
      name: form.name.value,
      phone: form.phone.value,
      email: form.email.value
    };

    var result = store.addUser(formData);
    if (!result.ok) {
      setMessage(result.message, true);
      return;
    }

    form.reset();
    setMessage("用户添加成功", false);
    renderUsers(store.queryUsers(queryInput.value));
  }

  function handleQuery() {
    var users = store.queryUsers(queryInput.value);
    renderUsers(users);
  }

  function handleReset() {
    queryInput.value = "";
    renderUsers(store.getAllUsers());
  }

  form.addEventListener("submit", handleAddUser);
  queryButton.addEventListener("click", handleQuery);
  resetButton.addEventListener("click", handleReset);

  renderUsers(store.getAllUsers());
})();
