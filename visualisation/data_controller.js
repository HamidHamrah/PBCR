// declare an object for pulled data
let routes = {};
let routesFiles = {};

// declare the arrays for pulled data
let dirConn;
let ripConn;
let ospfConn;
let bgpConn;
let isisConn;

function getRoutingFile(machineName){
	// instantiate variable to store returned JSON
	let string = null;
	let success = false;

	// make ajax JSON request from python server
	$.ajax({
		'async': false,
		'cache': false,
		'url': "http://localhost:3001/getFile/"+machineName,
		'dataType': "text",
		'success': function(data) {
			string = data;
			success = true;
		},
		'error': function() {
			console.log("Please ensure the python server is running and the lab files are in the correct directory");
		}
	});

	// exit the function if the file isn't returned
	if (!success) return false;

	// split the resulting text into array by line
	let res = string.split("\n");

	// instantiate the different arrays for routes
	ripConn = [];
	ospfConn = [];
	bgpConn = [];
	dirConn = [];
	isisConn = [];

	// instantiate a variable to give the loop memory of the past line
	let previousLineType = "";

	// instantiate an array to store every protocol line
	let rawRoutes = [];

	// loop through each line and, if it matches the route type, add it to the correct array (connections and raw list)
	for(let i in res){

		if(!res.hasOwnProperty(i)) continue;

		if(res[i].substring(0,3) === "C>*"){
			dirConn.push(res[i]);
			rawRoutes.push(res[i]);
		}

		switch(res[i].substring(0,1)){
			case "R":
				previousLineType = "R";
				ripConn.push(res[i]);
				rawRoutes.push(res[i]);
				break;
			case "O":
				previousLineType = "O";
				ospfConn.push(res[i]);
				rawRoutes.push(res[i]);
				break;
			case "I":
				previousLineType = "I";
				isisConn.push(res[i]);
				rawRoutes.push(res[i]);
				break;
			case "B":
				previousLineType = "B";
				bgpConn.push(res[i]);
				rawRoutes.push(res[i]);
				break;
			case " ":
				// switch to work out what the current line type is based on the previous line
				switch(previousLineType){
					case "R":
						ripConn.push(res[i]);
						rawRoutes.push(res[i]);
						break;
					case "O":
						ospfConn.push(res[i]);
						rawRoutes.push(res[i]);
						break;
					case "I":
						isisConn.push(res[i]);
						rawRoutes.push(res[i]);
						break;
					case "B":
						bgpConn.push(res[i]);
						rawRoutes.push(res[i]);
						break;
				}
				previousLineType = "";
				break;
		}
    }

	// save the split routes file for the current machine
	routes[machineName]={con: dirConn, isis: isisConn, ospf: ospfConn, rip: ripConn, bgp: bgpConn};

    // store the raw routes file array for the current array
	routesFiles[machineName] = rawRoutes;
}

function onClick(subnet, data){

    for(let n of data.nodes){
		if((n.group == "router" || n.group == "ixp") && n.pullData && !n.name.includes("int")){
			getRoutingFile(n.name)
		}
    }

    let ipv4Label = subnet.split('/')[0]

    let links = []
    
    // loop through the machines object so that routes can be found for every machine
	for(let m of data.nodes){

		if(!m.name || m.name.includes("int")){
			continue
		}

		// declare a variable to store whether the routes already exist
		let hopFound = false

		if((m.group == "router" || m.group == "ixp")& m.pullData){
			// instantiate variables to store the current machine name and the previous line from the routing file
			let machineName = m.name;
			let previousLine = "";

			// loop through every line in the raw routes array for the current machine
			for(let r of routesFiles[machineName]){

				// if the current line relates to the selected IP prefix OR the previous line relates to the selected
				// domain and the current line relates to the same IP in the same routing algorithm
				if(r.includes(ipv4Label) && r.includes(">*")){

					// if the current line hasn't been selected for use by the machine
					if(!r.includes(">")){

						// if the current line isn't labelled as inactive
						// if(!r.includes("inactive")){
						// 	// draw the route edge unselected and get the destination IP based on a comma
						//     let id = getID(data.nodes, r.substring(r.indexOf("via")+4, r.indexOf(",")))

						//     links.push({
						//         "source": m,
						//         "target": data.nodes[id-1]
						//     })
						// }
						// // else draw the route edge unselected and get the IP using "inactive"
						// else{
						//     let id = getID(data.nodes, r.substring(r.indexOf("via")+4, r.indexOf("inactive")))
						//     links.push({
						//         "source": m,
						//         "target": data.nodes[id-1]
						//     })
						// }
						// TODO: replace the drawrouteedge function as you only need IP and find the corresponding node ID
					}
					// else, if the current line is not directly connected, draw the edge as selected
					else if(!r.includes("directly")){
						if(hopFound){
							removeFromList(links, m)
						}
						let nextHop = r.substring(r.indexOf("via")+4, r.indexOf(","))
						if(r.includes("(recursive)")){
							nextHop = r.substring(r.indexOf("via")+4, r.indexOf("(recursive)")-1)
						}
						let id = getID(data.nodes, nextHop)
						let source = m
						let target = data.nodes[id-1]
						links.push({
							"source": source,
							"target": target
						})
						hopFound = true
					}
				}
				else if (previousLine.includes(ipv4Label) && r.includes("  *")){
					if(hopFound){
						removeFromList(links, m)
					}
					let nextHop = r.substring(r.indexOf("via")+4, r.indexOf(","))
					let id = getID(data.nodes, nextHop)
					let source = m
					let target = data.nodes[id-1]
					links.push({
						"source": source,
						"target": target
					})
					hopFound = true
				}
				// set the previous line for future use
				previousLine = r;
			}
		}
	}

    return links
}

function getID(nodes, ip){
    for(let n of nodes){
        if(n.ipAddresses.includes(ip+"/30")){
            return n.id
        }
    }
}

function removeFromList(arr, value){
	var i = 0;
	while (i < arr.length) {
		if (arr[i]["source"] === value) {
		arr.splice(i, 1);
		} else {
		++i;
		}
	}
	return arr;
}