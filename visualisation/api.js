var express = require('express');
var app = express();
var fs = require("fs");
var cors = require('cors');

app.use(cors())
app.use(express.json())

app.get('/getFile/:name', function (req, res) {
    fs.readFile( __dirname + "/../updated_lab/shared/routes/" + req.params.name +".log", 'utf8', function (err, data) {
        if(err){
            res.writeHead(404);
            res.end("Error: File not found");
        }
        else{
            res.set('Content-Type', 'text/plain');
            res.end(data);
        }
    });
})

app.get('/getVis', function (req, res) {
    fs.readFile( __dirname + "/generated_visualisation.json", 'utf8', function (err, data) {
        if(err){
            res.writeHead(404);
            res.end("Error: File not found");
        }
        else{
            res.end(data);
        }
    });
})

var server = app.listen(3001, function () {
   var host = server.address().address
   var port = server.address().port
   console.log("Visualisation API waiting at http://%s:%s", host, port)
})