const path = require('node:path');

module.exports = {
  mode: 'development',
  entry: './frontend/main.jsx',
  output: {
    filename: 'bundle.js',
    path: path.resolve(__dirname, 'dev-dist'),
    publicPath: '/',
    clean: true,
  },
  resolve: { extensions: ['.js', '.jsx'] },
  module: {
    rules: [
      {
        test: /\.jsx?$/,
        exclude: /node_modules/,
        use: {
          loader: 'babel-loader',
          options: {
            babelrc: false,
            configFile: false,
            presets: [['@babel/preset-react', { runtime: 'automatic' }]],
          },
        },
      },
      { test: /\.css$/, use: ['style-loader', 'css-loader'] },
      { test: /\.(woff2?|ttf)$/, type: 'asset/resource' },
    ],
  },
};
